"""Conversion d'un schéma draw.io en projet Mapline (.mapline) : chaque page devient un Flow, une Arborescence, ou les deux.

Portage en Python du script scripts/drawio-to-mapline.mjs de Mapline (aminart/Mapline) : mêmes règles, mêmes
messages. Le format produit est celui de Mapline (src/model/types.ts, version 2 du fichier projet).

Ajouts de ConvertHub, à reporter dans le script : calques et formes masqués ignorés, couleurs light-dark(…), variables
%nom% et infobulles, textes libres et post-it en notes, titres de cadres en étiquettes, flèches vers un groupe ou une
autre flèche, police et taille du texte, second chemin d'un écran d'Arborescence (« also »).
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

Mode = Literal["flow", "sitemap", "both", "map", "auto"]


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
    tooltip: str = ""


def _num(value: str | None) -> float:
    try:
        return float(value) if value is not None else 0.0
    except ValueError:
        return 0.0


def _placeholders(label: str, data: dict[str, str]) -> str:
    """« %nom% ouvre » → « Paul ouvre » : les variables d'une forme draw.io (placeholders=1) remplacées par ses
    données ; une variable inconnue reste telle quelle, « %% » donne « % »."""
    def value(m: re.Match[str]) -> str:
        key = m.group(1)
        if not key:
            return "%"
        return data[key] if key in data and key not in ("label", "placeholders") else m.group(0)

    return re.sub(r"%([A-Za-z0-9_\-]*)%", value, label)


def _cells(model: ElementTree.Element) -> list[Cell]:
    """Les cellules visibles d'une page ; draw.io enveloppe parfois une cellule dans <UserObject> ou <object>.

    Ce qui est masqué dans draw.io (calque ou forme décochés, contenu d'un groupe replié) est laissé de côté."""
    root = model.find("root")
    if root is None:
        return []
    out = []
    hidden: set[str] = set()
    folded: set[str] = set()
    for element in root:
        attrs = dict(element.attrib)
        cell = element
        tooltip = ""
        if element.tag in ("UserObject", "object"):
            cell = element.find("mxCell")
            if cell is None:
                continue
            data = dict(element.attrib)
            label = data.get("label", "")
            if data.get("placeholders") == "1" or "placeholders=1" in (cell.get("style") or "").split(";"):
                label = _placeholders(label, data)
            attrs = {**cell.attrib, "id": data.get("id", ""), "value": label}
            tooltip = label_text(data.get("tooltip", ""))
        elif element.tag != "mxCell":
            continue
        if cell.get("visible") == "0":
            hidden.add(attrs.get("id", ""))
        if cell.get("collapsed") == "1":
            folded.add(attrs.get("id", ""))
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
            source=attrs.get("source"), target=attrs.get("target"), geo=geo, tooltip=tooltip,
        ))
    if not hidden and not folded:
        return _compose(out)
    by_id = {c.id: c for c in out}

    def masked(c: Cell) -> bool:
        seen, cur, first = set(), c, True
        while cur is not None and cur.id not in seen:
            if cur.id in hidden or (not first and cur.id in folded):
                return True
            seen.add(cur.id)
            first = False
            cur = by_id.get(cur.parent) if cur.parent is not None else None
        return False

    return _compose([c for c in out if not masked(c)])


_CHOICE_SHAPES = re.compile(r"rhombus|mxgraph\.flowchart\.decision")
_TERMINAL_SHAPES = re.compile(r"ellipse|doubleEllipse|mxgraph\.flowchart\.(terminator|start_1|start_2|on-page_reference)|mxgraph\.bpmn\.(event|shape)")
_START_TEXT = re.compile(r"d[ée]but|d[ée]part|start|begin|entr[ée]e", re.IGNORECASE)
_END_TEXT = re.compile(r"fin|end|stop|sortie|exit|termin[ée]", re.IGNORECASE)


def _is_container(c: Cell, has_children: bool) -> bool:
    k = c.style.keys
    return k.get("swimlane") == "1" or c.style.base in ("swimlane", "group") or (has_children and k.get("container") == "1")


_NOTE_SHAPES = re.compile(r"note|note2|callout|mxgraph\.flowchart\.annotation_[12]|mxgraph\.basic\.(note|rectCallout|roundRectCallout|oval_callout)")


def _is_note(c: Cell) -> bool:
    """Un post-it, une bulle ou une annotation : un commentaire posé à côté des formes, pas une étape."""
    return bool(_NOTE_SHAPES.fullmatch(c.style.shape) or _NOTE_SHAPES.fullmatch(c.style.base))


TAG_LINE = re.compile(r"^(#\S+)(\s+#\S+)*$")


def split_tags(text: str) -> tuple[str, list[str]]:
    """« Choisit un créneau\\n#irritant #mobile » → le texte et ses étiquettes (dernière ligne faite de « #mot »)."""
    lines = text.split("\n")
    if len(lines) > 1 and TAG_LINE.match(lines[-1].strip()):
        return "\n".join(lines[:-1]).strip(), [t[1:] for t in lines[-1].split()]
    return text, []


def _compose(cells: list[Cell]) -> list[Cell]:
    """Les cartes dessinées en plusieurs morceaux : un rectangle (souvent vide), un texte posé dessus et des pastilles
    « #étiquette ». Elles redeviennent une seule forme : le rectangle prend le texte, puis les étiquettes en dernière
    ligne ; les flèches accrochées aux morceaux le sont au rectangle.

    Un rectangle n'est repris ainsi que s'il ne contient que des textes seuls, des pastilles « #mot » ou des formes
    vides : un couloir ou une bande qui contient de vraies cartes reste tel quel."""
    by_id = {c.id: c for c in cells}
    edge_ids = {c.id for c in cells if c.edge}

    def absolute(c: Cell) -> tuple[float, float]:
        x, y, seen, cur = c.geo.x, c.geo.y, set(), c
        while True:
            p = by_id.get(cur.parent) if cur.parent is not None else None
            if p is None or not p.vertex or p.id in seen:
                return x, y
            seen.add(p.id)
            x, y, cur = x + p.geo.x, y + p.geo.y, p

    def text(c: Cell) -> str:
        return label_text(c.value, c.style.keys.get("html") == "1")

    shapes = [c for c in cells if c.vertex and c.parent not in edge_ids and c.geo.w > 0 and c.geo.h > 0]
    if len(shapes) < 2:
        return cells
    parents = {c.parent for c in shapes}
    box = {c.id: (*absolute(c), c.geo.w, c.geo.h) for c in shapes}

    def inside(b: Cell, a: Cell) -> bool:
        bx, by, bw, bh = box[b.id]
        ax, ay, aw, ah = box[a.id]
        return (ax - 2 <= bx and ay - 2 <= by and bx + bw <= ax + aw + 2 and by + bh <= ay + ah + 2 and bw * bh < aw * ah)

    candidates = [a for a in shapes if not _is_container(a, a.id in parents) and not _is_caption(a) and a.style.base != "image"]
    absorbed: dict[str, str] = {}
    for a in sorted(candidates, key=lambda c: box[c.id][2] * box[c.id][3]):  # les plus petits d'abord
        if a.id in absorbed:
            continue
        within = [b for b in shapes if b.id not in absorbed and b is not a and inside(b, a)]
        captions = [b for b in within if _is_caption(b) and text(b)]
        chips = [b for b in within if not _is_caption(b) and TAG_LINE.match(text(b))]
        empty = [b for b in within if not text(b)]
        if not (captions or chips) or len(captions) + len(chips) + len(empty) != len(within):
            continue
        if not text(a) and not captions:
            continue
        own, tags = split_tags(text(a))
        lines = [own] if own else []
        lines += [text(b) for b in sorted(captions, key=lambda b: (box[b.id][1], box[b.id][0]))]
        for b in sorted(chips, key=lambda b: (box[b.id][1], box[b.id][0])):
            tags += [t[1:] for t in text(b).split()]
        body = "\n".join(lines)
        if tags:
            body += "\n" + " ".join(f"#{t}" for t in dict.fromkeys(tags))
        a.value = html.escape(body, quote=False).replace("\n", "<br>")
        a.style.keys["html"] = "1"
        for b in captions + chips:
            absorbed[b.id] = a.id
    if not absorbed:
        return cells
    for c in cells:
        if c.edge:
            c.source = absorbed.get(c.source, c.source) if c.source else c.source
            c.target = absorbed.get(c.target, c.target) if c.target else c.target
    return [c for c in cells if c.id not in absorbed]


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
    note: str = ""
    bold: bool = False
    tags: list[str] = field(default_factory=list)

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2


@dataclass
class Loose:
    """Un texte libre, un post-it ou le titre d'un cadre, avec sa place sur la page."""
    text: str
    x: float
    y: float
    w: float
    h: float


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
    loose: list[Loose] = field(default_factory=list)


def _gap(a: GNode | Loose, b: GNode | Loose) -> float:
    """La distance entre deux rectangles (0 s'ils se touchent)."""
    dx = max(a.x - (b.x + b.w), b.x - (a.x + a.w), 0)
    dy = max(a.y - (b.y + b.h), b.y - (a.y + a.h), 0)
    return (dx * dx + dy * dy) ** 0.5


def _whole_bold(value: str) -> bool:
    """Une étiquette HTML entièrement en gras (<b>…</b>), comme fontStyle=1."""
    inner = re.sub(r"^\s*(<(div|span|font|p)\b[^>]*>\s*)*", "", value or "", flags=re.IGNORECASE)
    return bool(re.match(r"<(b|strong)\b[^>]*>", inner, re.IGNORECASE)) and not re.sub(
        r"<(b|strong)\b[^>]*>[\s\S]*?</(b|strong)>|<[^>]+>|&nbsp;|\s", "", inner, flags=re.IGNORECASE)


def page_graph(model: ElementTree.Element) -> Graph:
    """Une page lue comme un graphe : formes (positions absolues), flèches, textes libres (post-it, légendes), et ce
    qui a été laissé de côté."""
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

    # Une flèche qui part d'une autre flèche (ou y arrive) : un embranchement, relié à la forme d'où part cette
    # flèche (ou à celle où elle arrive).
    def through(end: str | None, side: str) -> str | None:
        seen: set[str] = set()
        while end in edge_ids and end not in seen:
            seen.add(end)
            end = getattr(by_id[end], side)
        return None if end in edge_ids else end

    for e in edges:
        e.source, e.target = through(e.source, "source"), through(e.target, "target")

    # Une flèche accrochée à un cadre sans titre (un groupe) : reliée à la forme du cadre la plus proche de l'autre bout.
    def center(c: Cell) -> tuple[float, float]:
        x, y = absolute(c)
        return x + c.geo.w / 2, y + c.geo.h / 2

    def inside(frame: Cell) -> list[Cell]:
        out = []
        for c in shapes:
            cur, seen = by_id.get(c.parent) if c.parent else None, set()
            while cur is not None and cur.id not in seen:
                if cur.id == frame.id:
                    out.append(c)
                    break
                seen.add(cur.id)
                cur = by_id.get(cur.parent) if cur.parent else None
        return out

    def into(end: str | None, other: str | None) -> str | None:
        c = by_id.get(end) if end is not None else None
        if c is None or not _is_container(c, c.id in parents) or label_text(c.value, c.style.keys.get("html") == "1"):
            return end
        kids = [k for k in inside(c) if label_text(k.value, k.style.keys.get("html") == "1")]
        o = by_id.get(other) if other is not None else None
        if not kids or o is None:
            return end
        ox, oy = center(o)
        return min(kids, key=lambda k: (center(k)[0] - ox) ** 2 + (center(k)[1] - oy) ** 2).id

    for e in edges:
        e.source, e.target = into(e.source, e.target), into(e.target, e.source)
    connected = {end for e in edges for end in (e.source, e.target)}

    graph = Graph()
    edge_labels: dict[str, str] = {}
    frames: list[Loose] = []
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
        x, y = absolute(c)
        w, h = c.geo.w or 120, c.geo.h or 60
        if c.id not in connected and (container or _is_caption(c) or _is_note(c) or (not text and c.style.shape != "rhombus")):
            if text and container:
                frames.append(Loose(text.split("\n")[0], x, y, w, h))
            elif text:  # repris en note de la carte voisine, ou au-dessus des cartes
                graph.loose.append(Loose(text, x, y, w, h))
            elif c.tooltip:
                graph.loose.append(Loose(c.tooltip, x, y, w, h))
            continue
        graph.nodes.append(GNode(c.id, text, c.style, x, y, w, h, note=c.tooltip, bold=is_html and _whole_bold(c.value)))

    # Le titre d'un cadre ou d'un couloir devient une étiquette de chacune de ses cartes (le plus petit cadre d'abord).
    used: set[int] = set()
    for n in graph.nodes:
        around = [i for i, f in enumerate(frames) if f.x <= n.cx <= f.x + f.w and f.y <= n.cy <= f.y + f.h
                  and not (f.x == n.x and f.y == n.y and f.w == n.w and f.h == n.h)]
        if around:
            best = min(around, key=lambda i: frames[i].w * frames[i].h)
            n.tags.append(frames[best].text)
            used.add(best)
    graph.skipped += [f.text for i, f in enumerate(frames) if i not in used]

    ids = {n.id for n in graph.nodes}
    for e in edges:
        if e.source not in ids or e.target not in ids:
            graph.dangling += 1
            continue
        label = " ".join(x for x in (label_text(e.value, e.style.keys.get("html") == "1"), edge_labels.get(e.id)) if x)
        graph.links.append(GLink(e.id, e.source, e.target, label, e.style))  # type: ignore[arg-type]
    return graph


def attach_notes(graph: Graph) -> tuple[dict[str, list[str]], list[str]]:
    """Les textes libres : chacun en note de la carte la plus proche s'il la touche presque, sinon à part (dans
    l'ordre de lecture, de haut en bas)."""
    reach = max(40.0, _median([min(n.w, n.h) for n in graph.nodes]) * 0.75)
    notes: dict[str, list[str]] = {}
    apart: list[str] = []
    for t in sorted(graph.loose, key=lambda t: (t.y, t.x)):
        near = min(graph.nodes, key=lambda n: _gap(n, t), default=None)
        if near is not None and _gap(near, t) <= reach:
            notes.setdefault(near.id, []).append(t.text)
        else:
            apart.append(t.text)
    return notes, apart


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
    """#RGB ou #RRGGBB → #RRGGBB ; light-dark(clair, sombre) → la couleur claire (schémas draw.io qui suivent le
    thème) ; tout le reste (none, default, dégradés) → None."""
    if not isinstance(value, str):
        return None
    if m := re.fullmatch(r"\s*light-dark\(\s*([^,()]+?)\s*,.*\)\s*", value):
        value = m.group(1)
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


SIZES = (12, 13, 14, 16, 18, 20, 24, 28)  # tailles de texte proposées par Mapline (src/model/theme.ts)
_FONTS = (
    ("caveat", re.compile(r"architects daughter|comic|caveat|kalam|indie flower|gloria|patrick hand|xkcd|virgil|segoe print", re.I)),
    ("plex", re.compile(r"courier|mono|consolas|menlo|plex|code", re.I)),
    ("lora", re.compile(r"georgia|times|garamond|lora|merriweather|cambria|palatino|book antiqua|(?<!sans-)serif", re.I)),
)


def box_style(style: Style, bold: bool = False) -> dict[str, Any]:
    """Couleurs, police, taille et gras d'une forme draw.io, en BoxStyle Mapline (seulement ce qui change du défaut).

    draw.io écrit en 12 par défaut et Mapline en 14 : les tailles suivent cette proportion, arrondies aux tailles
    de Mapline."""
    k = style.keys
    s: dict[str, Any] = {}
    bg, bc, color = hex_color(k.get("fillColor")), hex_color(k.get("strokeColor")), hex_color(k.get("fontColor"))
    on_white = not bg or _luminance(bg) > 0.6
    if bg and bg != "#FFFFFF":
        s["bg"] = bg
    if bc and bc != "#000000" and (not on_white or _visible_on_white(bc)):
        s["bc"] = bc
    if color and color != "#000000" and (not on_white or _visible_on_white(color)):
        s["color"] = color
    family = k.get("fontFamily", "")
    font = next((f for f, pattern in _FONTS if pattern.search(family)), None) if family else None
    if font:
        s["font"] = font
    size = _num(k.get("fontSize")) if k.get("fontSize") else 12
    if size > 0 and size != 12:
        scaled = min(SIZES, key=lambda v: abs(v - size * 14 / 12))
        if scaled != 14:
            s["size"] = scaled
    if bold or (k.get("fontStyle") and int(_num(k["fontStyle"])) & 1):
        s["weight"] = 700
    return s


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
    notes, apart = attach_notes(graph)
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
        if colors and (s := box_style(src.style, src.bold)):
            styles[f"node:{node_id}"] = s
        text, tags = split_tags(src.text)
        text = text or {"start": "Début", "end": "Fin"}.get(kind, "")
        node: dict[str, Any] = {"id": node_id, "kind": kind, "col": p["col"], "row": p["row"], "text": text}
        if src.tags or tags:
            node["tags"] = list(dict.fromkeys(src.tags + tags))
        note = "\n\n".join(t for t in [src.note, *notes.get(src.id, [])] if t)
        if note:
            node["note"] = note
        flow_nodes.append(node)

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
    flow: dict[str, Any] = {"nodes": flow_nodes, "links": flow_links, "styles": styles}
    if apart:
        flow["brief"] = "\n\n".join(apart)
    return flow


def to_sitemap(graph: Graph) -> dict[str, Any]:
    """Une page en Arborescence Mapline : chaque ligne va d'un écran vers un écran en dessous, dans le sens où elle
    a été tracée (sauf si seul son départ a une pointe). Formes sans ligne : écrans globaux. Un écran atteint deux
    fois reste sous son premier parent, et garde l'autre chemin (« aussi depuis », tracé en pointillé dans Mapline).
    Les textes libres deviennent la note de l'écran voisin, ou le brouillon de l'arborescence."""
    nodes, links = graph.nodes, graph.links
    by_id = {n.id: n for n in nodes}
    notes, apart = attach_notes(graph)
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
        if source == target or target in children[source]:
            continue
        children[source].append(target)
        has_parent.add(target)
    linked = {end for l in links for end in (l.source, l.target)}
    visited: set[str] = set()
    screens: dict[str, dict[str, Any]] = {}
    tree_parent: dict[str, str] = {}

    def screen(n: GNode) -> dict[str, Any]:
        out: dict[str, Any] = {"id": uid(), "name": n.text, "status": "new", "children": []}
        note = "\n\n".join(t for t in [n.note, *notes.get(n.id, [])] if t)
        if note:
            out["note"] = note
        screens[n.id] = out
        return out

    def build(n: GNode) -> dict[str, Any]:
        visited.add(n.id)
        out = screen(n)
        for c in sorted((by_id[i] for i in children[n.id]), key=order_key):
            if c.id not in visited:
                tree_parent[c.id] = n.id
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
    for source, targets in children.items():  # les autres chemins vers un écran déjà placé
        for target in targets:
            if tree_parent.get(target) != source and source in screens and target in screens:
                also = screens[target].setdefault("also", [])
                if screens[source]["id"] not in also:
                    also.append(screens[source]["id"])
    globals_ = [screen(n) for n in sorted((n for n in nodes if n.id not in linked), key=order_key)]
    sitemap: dict[str, Any] = {"roots": roots, "globals": globals_}
    if apart:
        sitemap["draft"] = "\n\n".join(apart)
    return sitemap


def _count(screens: list[dict[str, Any]]) -> int:
    return sum(1 + _count(s["children"]) for s in screens)


def convert(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[dict[str, Any], list[str]]:
    """Un fichier draw.io entier en projet Mapline ; le rapport dit ce que chaque page a donné (mêmes messages que
    le script de Mapline)."""
    project, report, _ = convert_with_pages(content, extension, title, mode, colors)
    return project, report


def convert_with_pages(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    """Comme convert, avec en plus le détail de chaque page (pour des messages rédigés autrement dans l'interface).

    Ajouts de ConvertHub au script de Mapline : le mode « map » (Carte d'expérience, voir drawio_carte), le mode
    « auto » (type reconnu page par page) et le type demandé entre crochets à la fin du nom d'une page, qui passe
    avant le mode choisi (voir drawio_type)."""
    from .drawio_carte import to_mission_map
    from .drawio_type import NOMS, page_tag, recognize

    if mode not in ("flow", "sitemap", "both", "map", "auto"):
        raise ValueError(f"Type de document inconnu : {mode}.")
    models = read_models(content, extension)
    docs: list[dict[str, Any]] = []
    report: list[str] = []
    pages: list[dict[str, Any]] = []
    many = len(models) > 1
    for page_name, model in models:
        page_name, tagged, tag = page_tag(page_name)
        name = "" if not many and default_page_name(page_name) else page_name
        shown = name or "unique"
        graph = page_graph(model)
        page_mode, why = (tagged, f"demandé par {tag} dans le nom") if tagged else (mode, "")
        if page_mode == "auto":
            page_mode, why = recognize(model, graph)
            why = f"reconnue : {why}" if why else ""
        page: dict[str, Any] = {"name": name, "dangling": graph.dangling, "skipped": list(graph.skipped)}
        if why:
            page["type"], page["raison"] = NOMS[page_mode], why
        pages.append(page)
        chosen = f" [{NOMS[page_mode]}, {why}]" if why else ""

        if page_mode == "map":
            blueprint, info = to_mission_map(model, colors)
            page["dangling"], page["skipped"] = info["dangling"], info["skipped"]
            if blueprint is None:
                page["empty"] = page["carte"] = True
                report.append(f"Page « {shown} » : aucune carte, ignorée.")
                continue
            page["map"] = m = info["map"]
            docs.append({"id": uid(), "kind": "mission-map", "name": name, "map": blueprint})
            report.append(f"Page « {shown} » → Carte d'expérience : {_nb(m['personas'], 'persona')}, {_nb(m['steps'], 'étape')}, "
                          f"{_nb(m['cards'], 'carte')}, {_nb(m['links'], 'lien')}{chosen}.")
            continue

        if not graph.nodes:
            page["empty"] = True
            report.append(f"Page « {shown} » : aucune forme, ignorée.")
            continue
        notes = []
        if graph.dangling:
            notes.append(f"{graph.dangling} flèche(s) sans forme à un bout ignorée(s)")
        if graph.loose:
            notes.append(f"{len(graph.loose)} texte(s) libre(s) repris en note")
            page["notes"] = len(graph.loose)
        if graph.skipped:
            listed = ", ".join(f"« {s} »" for s in graph.skipped[:5])
            notes.append(f"cadres sans carte ignorés : {listed}{'…' if len(graph.skipped) > 5 else ''}")
        suffix = f" ({' ; '.join(notes)})" if notes else ""
        if page_mode in ("flow", "both"):
            flow = to_flow(graph, colors)
            docs.append({"id": uid(), "kind": "flow", "name": name, "flow": flow})
            page["flow"] = {"cards": len(flow["nodes"]), "links": len(flow["links"])}
            report.append(f"Page « {shown} » → Flow : {len(flow['nodes'])} cartes, {len(flow['links'])} flèches{suffix}{chosen}.")
        if page_mode in ("sitemap", "both"):
            sitemap = to_sitemap(graph)
            docs.append({"id": uid(), "kind": "sitemap", "name": name, "sitemap": sitemap})
            page["sitemap"] = {"screens": _count(sitemap["roots"]), "globals": len(sitemap["globals"])}
            report.append(f"Page « {shown} » → Arborescence : {_count(sitemap['roots'])} écrans dans l'arbre, "
                          f"{len(sitemap['globals'])} écran(s) global(aux){suffix}{chosen}.")
    if not docs:
        raise ValueError("Aucune page avec des formes : rien à convertir.")
    return {"version": 2, "title": title, "docs": docs}, report, pages


def _nb(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def convert_to_bytes(content: bytes, extension: str, title: str = "", mode: Mode = "flow", colors: bool = True) -> tuple[bytes, list[dict[str, Any]]]:
    project, _, pages = convert_with_pages(content, extension, title, mode, colors)
    return json.dumps(project, ensure_ascii=False, indent=2).encode("utf-8"), pages
