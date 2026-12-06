"""Conversion d'un schéma draw.io en projet Mapline (.mapline) : chaque page devient un Flow, une Arborescence, ou les deux.

Portage en Python du script scripts/drawio-to-mapline.mjs de Mapline (aminart/Mapline) : mêmes règles, mêmes
messages. Le format produit est celui de Mapline (src/model/types.ts, version 2 du fichier projet).
"""
from __future__ import annotations

import html
import json
import re
import secrets
import string
from dataclasses import dataclass, field
from typing import Any, Literal
from xml.etree import ElementTree

from .drawio_fichier import default_page_name, read_models

Mode = Literal["flow", "sitemap", "both", "map"]


# ---------------------------------------------------------------------------- draw.io : cellules et styles

@dataclass
class Style:
    shape: str
    base: str
    keys: dict[str, str]


def parse_style(style: str | None) -> Style:
    """« rhombus;whiteSpace=wrap;fillColor=#fff » → forme, premier mot, clés."""
    keys: dict[str, str] = {}
    first = ""
    for part in (style or "").split(";"):
        if not part:
            continue
        key, sep, value = part.partition("=")
        if not sep:
            first = first or key
            keys[key] = "1"
        else:
            keys[key] = value
    return Style(shape=keys.get("shape", first), base=first, keys=keys)


def label_text(value: str | None, is_html: bool = False) -> str:
    """Le texte d'une étiquette draw.io, souvent du HTML : retours à la ligne gardés, balises retirées."""
    s = value or ""
    if is_html or re.search(r"<[a-z][\s\S]*>", s, re.IGNORECASE):
        s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
        s = re.sub(r"</(div|p|li|h[1-6]|tr)>", "\n", s, flags=re.IGNORECASE)
        s = re.sub(r"<li[^>]*>", "• ", s, flags=re.IGNORECASE)
        s = re.sub(r"<[^>]+>", "", s)
        s = html.unescape(s)
    s = s.replace("\xa0", " ")
    s = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in s.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", s).strip()


@dataclass
class Geo:
    x: float = 0
    y: float = 0
    w: float = 0
    h: float = 0
    source_point: tuple[float, float] | None = None
    target_point: tuple[float, float] | None = None


@dataclass
class Cell:
    id: str
    value: str
    style: Style
    vertex: bool
    edge: bool
    parent: str | None
    source: str | None
    target: str | None
    geo: Geo


def _num(value: str | None) -> float:
    try:
        return float(value) if value is not None else 0.0
    except ValueError:
        return 0.0


def _cells(model: ElementTree.Element) -> list[Cell]:
    """Les cellules d'une page ; draw.io enveloppe parfois une cellule dans <UserObject> ou <object>."""
    root = model.find("root")
    if root is None:
        return []
    out = []
    for element in root:
        attrs = dict(element.attrib)
        cell = element
        if element.tag in ("UserObject", "object"):
            cell = element.find("mxCell")
            if cell is None:
                continue
            attrs = {**cell.attrib, "id": element.get("id", ""), "value": element.get("label", "")}
        elif element.tag != "mxCell":
            continue
        g = cell.find("mxGeometry")
        geo = Geo()
        if g is not None:
            geo = Geo(_num(g.get("x")), _num(g.get("y")), _num(g.get("width")), _num(g.get("height")))
            for point in g.findall("mxPoint"):
                xy = (_num(point.get("x")), _num(point.get("y")))
                if point.get("as") == "sourcePoint":
                    geo.source_point = xy
                elif point.get("as") == "targetPoint":
                    geo.target_point = xy
        out.append(Cell(
            id=attrs.get("id", ""), value=attrs.get("value", ""), style=parse_style(attrs.get("style")),
            vertex=attrs.get("vertex") == "1", edge=attrs.get("edge") == "1", parent=attrs.get("parent"),
            source=attrs.get("source"), target=attrs.get("target"), geo=geo,
        ))
    return out


_CHOICE_SHAPES = re.compile(r"rhombus|mxgraph\.flowchart\.decision")
_TERMINAL_SHAPES = re.compile(r"ellipse|doubleEllipse|mxgraph\.flowchart\.(terminator|start_1|start_2|on-page_reference)|mxgraph\.bpmn\.(event|shape)")
_START_TEXT = re.compile(r"d[ée]but|d[ée]part|start|begin|entr[ée]e", re.IGNORECASE)
_END_TEXT = re.compile(r"fin|end|stop|sortie|exit|termin[ée]", re.IGNORECASE)


def _is_container(c: Cell, has_children: bool) -> bool:
    k = c.style.keys
    return k.get("swimlane") == "1" or c.style.base in ("swimlane", "group") or (has_children and k.get("container") == "1")


def _is_caption(c: Cell) -> bool:
    k = c.style.keys
    return c.style.base in ("text", "label") or (
        k.get("strokeColor") == "none" and k.get("fillColor") in ("none", None) and c.style.base != "ellipse"
    )


@dataclass
class GNode:
    id: str
    text: str
    style: Style
    x: float
    y: float
    w: float
    h: float

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class GLink:
    id: str
    source: str
    target: str
    label: str
    style: Style


@dataclass
class Graph:
    nodes: list[GNode] = field(default_factory=list)
    links: list[GLink] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    dangling: int = 0


def page_graph(model: ElementTree.Element) -> Graph:
    """Une page lue comme un graphe : formes (positions absolues), flèches, et ce qui a été laissé de côté."""
    cells = _cells(model)
    by_id = {c.id: c for c in cells}
    root_id = next((c.id for c in cells if c.parent is None), None)

    def is_layer(c: Cell | None) -> bool:
        return c is not None and not c.vertex and not c.edge and (c.parent is None or c.parent == root_id)

    def absolute(c: Cell) -> tuple[float, float]:
        x, y, seen, cur = c.geo.x, c.geo.y, set(), c
        while True:
            p = by_id.get(cur.parent) if cur.parent is not None else None
            if p is None or is_layer(p) or not p.vertex or p.id in seen:
                return x, y
            seen.add(p.id)
            x, y, cur = x + p.geo.x, y + p.geo.y, p

    edges = [c for c in cells if c.edge]
    edge_ids = {e.id for e in edges}
    parents = {c.parent for c in cells if c.vertex and c.parent not in edge_ids}
    shapes = [c for c in cells if c.vertex and c.parent not in edge_ids and not _is_container(c, c.id in parents) and not _is_caption(c)]

    def under(point: tuple[float, float] | None, parent_id: str | None) -> str | None:
        """Une flèche tracée jusqu'à une forme sans y être accrochée : la forme sous son extrémité."""
        if point is None:
            return None
        p = by_id.get(parent_id) if parent_id is not None else None
        ox, oy = absolute(p) if p is not None and p.vertex else (0.0, 0.0)
        x, y, m = point[0] + ox, point[1] + oy, 12
        best: Cell | None = None
        for c in shapes:
            ax, ay = absolute(c)
            if ax - m <= x <= ax + c.geo.w + m and ay - m <= y <= ay + c.geo.h + m and (best is None or c.geo.w * c.geo.h < best.geo.w * best.geo.h):
                best = c
        return best.id if best else None

    for e in edges:
        if e.source is None:
            e.source = under(e.geo.source_point, e.parent)
        if e.target is None:
            e.target = under(e.geo.target_point, e.parent)
    connected = {end for e in edges for end in (e.source, e.target)}

    graph = Graph()
    edge_labels: dict[str, str] = {}
    for c in cells:
        if not c.vertex:
            continue
        is_html = c.style.keys.get("html") == "1"
        if c.parent in edge_ids:  # texte posé sur une flèche
            t = label_text(c.value, is_html)
            if t:
                edge_labels[c.parent] = " ".join(x for x in (edge_labels.get(c.parent), t) if x)
            continue
        text = label_text(c.value, is_html)
        container = _is_container(c, c.id in parents)
        if c.id not in connected and (container or _is_caption(c) or (not text and c.style.shape != "rhombus")):
            if text:
                graph.skipped.append(text.split("\n")[0])
            continue
        x, y = absolute(c)
        graph.nodes.append(GNode(c.id, text, c.style, x, y, c.geo.w or 120, c.geo.h or 60))

    ids = {n.id for n in graph.nodes}
    for e in edges:
        if e.source not in ids or e.target not in ids:
            graph.dangling += 1
            continue
        label = " ".join(x for x in (label_text(e.value, e.style.keys.get("html") == "1"), edge_labels.get(e.id)) if x)
        graph.links.append(GLink(e.id, e.source, e.target, label, e.style))  # type: ignore[arg-type]
    return graph


# ---------------------------------------------------------------------------- documents Mapline

_ALPHABET = string.ascii_lowercase + string.digits


def uid() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(8))


def _median(values: list[float]) -> float:
    s = sorted(values)
    return s[len(s) // 2] if s else 0


def _bands(values: list[float], tol: float) -> dict[float, int]:
    """Regroupe des valeurs en bandes : une nouvelle bande commence au-delà de `tol` après le début de la précédente."""
    band: dict[float, int] = {}
    index, start = -1, float("-inf")
    for v in sorted(set(values)):
        if v - start > tol:
            index += 1
            start = v
        band[v] = index
    return band


def hex_color(value: Any) -> str | None:
    """#RGB ou #RRGGBB → #RRGGBB ; tout le reste (none, default, dégradés) → None."""
    if not isinstance(value, str):
        return None
    m = re.fullmatch(r"#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value.strip())
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c + c for c in h)
    return f"#{h.upper()}"


def _luminance(hex_value: str) -> float:
    def channel(i: int) -> float:
        c = int(hex_value[i:i + 2], 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)


def _visible_on_white(hex_value: str | None) -> str | None:
    """Couleur gardée seulement si elle se voit sur une carte blanche (schémas dessinés sur fond sombre)."""
    return hex_value if hex_value and _luminance(hex_value) < 0.8 else None


def _side_of(x: str | None, y: str | None) -> str | None:
    if x is None or y is None:
        return None
    fx, fy = _num(x), _num(y)
    if fx == 0:
        return "left"
    if fx == 1:
        return "right"
    if fy == 0:
        return "top"
    if fy == 1:
        return "bottom"
    return None


def _node_kind(n: GNode, incoming: bool, outgoing: bool) -> str:
    if _CHOICE_SHAPES.fullmatch(n.style.shape) or _CHOICE_SHAPES.fullmatch(n.style.base):
        return "choice"
    first_line = n.text.split("\n")[0]
    if _START_TEXT.fullmatch(first_line):
        return "start"
    if _END_TEXT.fullmatch(first_line):
        return "end"
    k = n.style.keys
    round_pill = k.get("rounded") == "1" and _num(k.get("arcSize", "0")) >= 40
    if _TERMINAL_SHAPES.fullmatch(n.style.shape) or _TERMINAL_SHAPES.fullmatch(n.style.base) or round_pill:
        if not incoming and outgoing:
            return "start"
        if incoming and not outgoing:
            return "end"
        if not incoming and not outgoing:
            return "start"
    return "activity"


def to_flow(graph: Graph, colors: bool = True) -> dict[str, Any]:
    """Une page en Flow Mapline : les formes posées sur la grille dans l'ordre où draw.io les montre."""
    nodes, links = graph.nodes, graph.links
    incoming = {l.target for l in links}
    outgoing = {l.source for l in links}
    col_of = _bands([n.cx for n in nodes], max(30, _median([n.w for n in nodes]) * 0.5))
    row_of = _bands([n.cy for n in nodes], max(20, _median([n.h for n in nodes]) * 0.5))
    placed = [{"src": n, "col": col_of[n.cx], "row": row_of[n.cy]} for n in nodes]

    # Deux formes dans une même case : des colonnes sont ouvertes à côté, en partant de la droite.
    cells: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for p in placed:
        cells.setdefault((p["col"], p["row"]), []).append(p)
    crowded = sorted((g for g in cells.values() if len(g) > 1), key=lambda g: -g[0]["col"])
    for group in crowded:
        col, extra = group[0]["col"], len(group) - 1
        for p in placed:
            if p["col"] > col:
                p["col"] += extra
        for i, p in enumerate(sorted(group, key=lambda p: p["src"].cx)):
            p["col"] = col + i

    ids = {n.id: uid() for n in nodes}
    styles: dict[str, dict[str, Any]] = {}
    flow_nodes = []
    for p in placed:
        src: GNode = p["src"]
        kind = _node_kind(src, src.id in incoming, src.id in outgoing)
        node_id = ids[src.id]
        if colors:
            k = src.style.keys
            s: dict[str, Any] = {}
            bg, bc, color = hex_color(k.get("fillColor")), hex_color(k.get("strokeColor")), hex_color(k.get("fontColor"))
            on_white = not bg or _luminance(bg) > 0.6
            if bg and bg != "#FFFFFF":
                s["bg"] = bg
            if bc and bc != "#000000" and (not on_white or _visible_on_white(bc)):
                s["bc"] = bc
            if color and color != "#000000" and (not on_white or _visible_on_white(color)):
                s["color"] = color
            if k.get("fontStyle") and int(_num(k["fontStyle"])) & 1:
                s["weight"] = 700
            if s:
                styles[f"node:{node_id}"] = s
        text = src.text or {"start": "Début", "end": "Fin"}.get(kind, "")
        flow_nodes.append({"id": node_id, "kind": kind, "col": p["col"], "row": p["row"], "text": text})

    seen: set[tuple[str, str]] = set()
    flow_links = []
    for l in links:
        source, target = ids[l.source], ids[l.target]
        if source == target or (source, target) in seen:
            continue
        seen.add((source, target))
        k = l.style.keys
        link: dict[str, Any] = {"id": uid(), "from": source, "to": target}
        if l.label:
            link["label"] = l.label
        if k.get("dashed") == "1":
            link["style"] = "dotted" if re.fullmatch(r"\s*[0-2](\s+[0-4])?\s*", k.get("dashPattern", "")) else "dashed"
        color = _visible_on_white(hex_color(k.get("strokeColor"))) if colors else None
        if color and color != "#000000":
            link["color"] = color
        from_side, to_side = _side_of(k.get("exitX"), k.get("exitY")), _side_of(k.get("entryX"), k.get("entryY"))
        if from_side:
            link["fromSide"] = from_side
        if to_side:
            link["toSide"] = to_side
        # Une flèche tracée à l'envers (seulement une pointe au départ) va dans l'autre sens.
        if k.get("endArrow") in ("none", "") and k.get("startArrow") not in (None, "", "none"):
            link["from"], link["to"] = link["to"], link["from"]
            link.pop("fromSide", None)
            link.pop("toSide", None)
            if to_side:
                link["fromSide"] = to_side
            if from_side:
                link["toSide"] = from_side
        flow_links.append(link)
    return {"nodes": flow_nodes, "links": flow_links, "styles": styles}


def to_sitemap(graph: Graph) -> dict[str, Any]:
    """Une page en Arborescence Mapline : chaque ligne va d'un écran vers un écran en dessous, dans le sens où elle
    a été tracée (sauf si seul son départ a une pointe). Formes sans ligne : écrans globaux. Un écran atteint deux
    fois reste sous son premier parent."""
    nodes, links = graph.nodes, graph.links
    by_id = {n.id: n for n in nodes}
    vertical = sum(abs(by_id[l.target].cy - by_id[l.source].cy) - abs(by_id[l.target].cx - by_id[l.source].cx) for l in links) >= 0

    def before(n: GNode) -> tuple[float, float]:
        return (n.cy, n.cx) if vertical else (n.cx, n.cy)

    def order_key(n: GNode) -> tuple[float, float]:
        return (n.cx, n.cy) if vertical else (n.cy, n.cx)

    children: dict[str, list[str]] = {n.id: [] for n in nodes}
    has_parent: set[str] = set()
    for l in links:
        source, target = l.source, l.target
        k = l.style.keys
        if k.get("endArrow") == "none" and k.get("startArrow") not in (None, "", "none"):
            source, target = target, source
        if source == target:
            continue
        children[source].append(target)
        has_parent.add(target)
    linked = {end for l in links for end in (l.source, l.target)}
    visited: set[str] = set()

    def build(n: GNode) -> dict[str, Any]:
        visited.add(n.id)
        out: dict[str, Any] = {"id": uid(), "name": n.text, "status": "new", "children": []}
        for c in sorted((by_id[i] for i in children[n.id]), key=order_key):
            if c.id not in visited:
                out["children"].append(build(c))
        return out

    roots = []
    candidates = sorted((n for n in nodes if n.id in linked), key=before)
    for n in candidates:
        if n.id not in has_parent and n.id not in visited:
            roots.append(build(n))
    for n in candidates:  # boucles sans sommet : la forme la plus haute restante commence un arbre
        if n.id not in visited:
            roots.append(build(n))
    globals_ = [{"id": uid(), "name": n.text, "status": "new", "children": []} for n in sorted((n for n in nodes if n.id not in linked), key=order_key)]
    return {"roots": roots, "globals": globals_}


def _count(screens: list[dict[str, Any]]) -> int:
    return sum(1 + _count(s["children"]) for s in screens)


def convert(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[dict[str, Any], list[str]]:
    """Un fichier draw.io entier en projet Mapline ; le rapport dit ce que chaque page a donné (mêmes messages que
    le script de Mapline)."""
    project, report, _ = convert_with_pages(content, extension, title, mode, colors)
    return project, report


def convert_with_pages(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    """Comme convert, avec en plus le détail de chaque page (pour des messages rédigés autrement dans l'interface)."""
    if mode not in ("flow", "sitemap", "both", "map"):
        raise ValueError(f"Type de document inconnu : {mode}.")
    if mode == "map":
        return _convert_maps(content, extension, title, colors)
    models = read_models(content, extension)
    docs: list[dict[str, Any]] = []
    report: list[str] = []
    pages: list[dict[str, Any]] = []
    many = len(models) > 1
    for page_name, model in models:
        name = "" if not many and default_page_name(page_name) else page_name
        shown = name or "unique"
        graph = page_graph(model)
        page: dict[str, Any] = {"name": name, "dangling": graph.dangling, "skipped": list(graph.skipped)}
        pages.append(page)
        if not graph.nodes:
            page["empty"] = True
            report.append(f"Page « {shown} » : aucune forme, ignorée.")
            continue
        notes = []
        if graph.dangling:
            notes.append(f"{graph.dangling} flèche(s) sans forme à un bout ignorée(s)")
        if graph.skipped:
            listed = ", ".join(f"« {s} »" for s in graph.skipped[:5])
            notes.append(f"textes seuls ou conteneurs ignorés : {listed}{'…' if len(graph.skipped) > 5 else ''}")
        suffix = f" ({' ; '.join(notes)})" if notes else ""
        if mode in ("flow", "both"):
            flow = to_flow(graph, colors)
            docs.append({"id": uid(), "kind": "flow", "name": name, "flow": flow})
            page["flow"] = {"cards": len(flow["nodes"]), "links": len(flow["links"])}
            report.append(f"Page « {shown} » → Flow : {len(flow['nodes'])} cartes, {len(flow['links'])} flèches{suffix}.")
        if mode in ("sitemap", "both"):
            sitemap = to_sitemap(graph)
            docs.append({"id": uid(), "kind": "sitemap", "name": name, "sitemap": sitemap})
            page["sitemap"] = {"screens": _count(sitemap["roots"]), "globals": len(sitemap["globals"])}
            report.append(f"Page « {shown} » → Arborescence : {_count(sitemap['roots'])} écrans dans l'arbre, "
                          f"{len(sitemap['globals'])} écran(s) global(aux){suffix}.")
    if not docs:
        raise ValueError("Aucune page avec des formes : rien à convertir.")
    return {"version": 2, "title": title, "docs": docs}, report, pages


def _convert_maps(content: bytes, extension: str, title: str, colors: bool) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    """Chaque page en Carte d'expérience (lecture en grille : voir drawio_carte). Ajout du Convertisseur, absent du
    script de Mapline."""
    from .drawio_carte import to_mission_map

    models = read_models(content, extension)
    docs: list[dict[str, Any]] = []
    report: list[str] = []
    pages: list[dict[str, Any]] = []
    many = len(models) > 1
    for page_name, model in models:
        name = "" if not many and default_page_name(page_name) else page_name
        blueprint, info = to_mission_map(model, colors)
        page: dict[str, Any] = {"name": name, "dangling": info["dangling"], "skipped": info["skipped"]}
        pages.append(page)
        if blueprint is None:
            page["empty"] = page["carte"] = True
            report.append(f"Page « {name or 'unique'} » : aucune carte, ignorée.")
            continue
        page["map"] = info["map"]
        docs.append({"id": uid(), "kind": "mission-map", "name": name, "map": blueprint})
        m = info["map"]
        report.append(f"Page « {name or 'unique'} » → Carte d'expérience : {_nb(m['personas'], 'persona')}, {_nb(m['steps'], 'étape')}, "
                      f"{_nb(m['cards'], 'carte')}, {_nb(m['links'], 'lien')}.")
    if not docs:
        raise ValueError("Aucune page avec des cartes : rien à convertir.")
    return {"version": 2, "title": title, "docs": docs}, report, pages


def _nb(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def convert_to_bytes(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[bytes, list[dict[str, Any]]]:
    project, _, pages = convert_with_pages(content, extension, title, mode, colors)
    return json.dumps(project, ensure_ascii=False, indent=2).encode("utf-8"), pages
