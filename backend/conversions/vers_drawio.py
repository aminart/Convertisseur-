"""Vers draw.io : un projet Mapline (Flows et Arborescences) devient un schéma .drawio ; une image exportée de draw.io
avec le schéma inclus (.drawio.png, .drawio.svg) rend son schéma modifiable.

Chaque Flow et chaque Arborescence du projet devient une page draw.io, nommée comme le document. Les cartes
d'expérience et les fiches personas n'ont pas d'équivalent dans draw.io : elles sont signalées et laissées de côté.
Le schéma produit se reconvertit en .mapline sans perte de structure (types de cartes, sens des flèches, arbre).
"""
from __future__ import annotations

import html
import json
from typing import Any
from xml.etree import ElementTree

from .drawio_fichier import xml_from_file

# Grille d'un Flow Mapline : une colonne, une ligne → des positions draw.io
_COL, _ROW = 200, 130
_SIZES = {"activity": (140, 60), "choice": (120, 80), "start": (110, 44), "end": (110, 44)}
_SHAPES = {
    "activity": "rounded=1;whiteSpace=wrap;html=1;",
    "choice": "rhombus;whiteSpace=wrap;html=1;",
    "start": "ellipse;whiteSpace=wrap;html=1;fillColor=#D5E8D4;strokeColor=#82B366;",
    "end": "ellipse;whiteSpace=wrap;html=1;fillColor=#F8CECC;strokeColor=#B85450;",
}
_SIDES = {"left": (0, 0.5), "right": (1, 0.5), "top": (0.5, 0), "bottom": (0.5, 1)}
# Arborescence : couleur de la carte selon le statut de l'écran
_STATUS_FILL = {"existing": "#F5F5F5", "new": "#DAE8FC", "redo": "#FFE6CC"}
_STATUS_STROKE = {"existing": "#999999", "new": "#6C8EBF", "redo": "#D79B00"}
_SCREEN_W, _SCREEN_H, _GAP_X, _GAP_Y = 150, 56, 30, 90


class NotConvertible(ValueError):
    pass


def _label(text: str) -> str:
    """Texte brut → étiquette draw.io en HTML (html=1) : retours à la ligne gardés."""
    return "<br>".join(html.escape(line, quote=False) for line in text.split("\n"))


class _Page:
    def __init__(self, name: str, number: int) -> None:
        self.diagram = ElementTree.Element("diagram", name=name or "Page", id=f"page-{number}")
        model = ElementTree.SubElement(self.diagram, "mxGraphModel", grid="1", gridSize="10", guides="1", arrows="1",
                                       connect="1", page="1", pageWidth="1169", pageHeight="827")
        self.root = ElementTree.SubElement(model, "root")
        ElementTree.SubElement(self.root, "mxCell", id="0")
        ElementTree.SubElement(self.root, "mxCell", id="1", parent="0")
        self.count = 0

    def _id(self) -> str:
        self.count += 1
        return f"c{self.count}"

    def vertex(self, text: str, style: str, x: float, y: float, w: float, h: float) -> str:
        cell_id = self._id()
        cell = ElementTree.SubElement(self.root, "mxCell", id=cell_id, value=_label(text), style=style, vertex="1", parent="1")
        ElementTree.SubElement(cell, "mxGeometry", x=f"{x:g}", y=f"{y:g}", width=f"{w:g}", height=f"{h:g}", **{"as": "geometry"})
        return cell_id

    def edge(self, source: str, target: str, style: str, label: str = "") -> None:
        cell = ElementTree.SubElement(self.root, "mxCell", id=self._id(), value=_label(label), style=style, edge="1",
                                      parent="1", source=source, target=target)
        ElementTree.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})


def _flow_page(name: str, flow: dict[str, Any], number: int) -> _Page:
    page = _Page(name, number)
    styles = flow.get("styles") if isinstance(flow.get("styles"), dict) else {}
    ids: dict[str, str] = {}
    for node in flow.get("nodes") or []:
        if not isinstance(node, dict) or not node.get("id"):
            continue
        kind = node.get("kind") if node.get("kind") in _SHAPES else "activity"
        w, h = _SIZES[kind]
        col = node.get("col") if isinstance(node.get("col"), (int, float)) else 0
        row = node.get("row") if isinstance(node.get("row"), (int, float)) else 0
        style = _SHAPES[kind]
        custom = styles.get(f"node:{node['id']}") if isinstance(styles.get(f"node:{node['id']}"), dict) else {}
        for key, drawio_key in (("bg", "fillColor"), ("bc", "strokeColor"), ("color", "fontColor")):
            if isinstance(custom.get(key), str):
                style = _set(style, drawio_key, custom[key])
        if custom.get("weight") == 700:
            style = _set(style, "fontStyle", "1")
        text = str(node.get("text") or "")
        tags = [t for t in node.get("tags") or [] if isinstance(t, str) and t.strip()]
        if tags:
            text += "\n" + " ".join(f"#{t.strip()}" for t in tags)
        ids[node["id"]] = page.vertex(text, style, col * _COL + (_COL - w) / 2, row * _ROW + (_ROW - h) / 2, w, h)
    for link in flow.get("links") or []:
        if not isinstance(link, dict) or link.get("from") not in ids or link.get("to") not in ids:
            continue
        style = "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=classic;"
        if link.get("style") == "dashed":
            style += "dashed=1;"
        elif link.get("style") == "dotted":
            style += "dashed=1;dashPattern=1 2;"
        if isinstance(link.get("color"), str):
            style += f"strokeColor={link['color']};"
        for side_key, prefix in (("fromSide", "exit"), ("toSide", "entry")):
            if link.get(side_key) in _SIDES:
                x, y = _SIDES[link[side_key]]
                style += f"{prefix}X={x:g};{prefix}Y={y:g};{prefix}Dx=0;{prefix}Dy=0;"
        page.edge(ids[link["from"]], ids[link["to"]], style, str(link.get("label") or ""))
    return page


def _set(style: str, key: str, value: str) -> str:
    parts = [p for p in style.split(";") if p and not p.startswith(f"{key}=")]
    return ";".join(parts + [f"{key}={value}"]) + ";"


def _screen_style(screen: dict[str, Any]) -> str:
    status = screen.get("status") if screen.get("status") in _STATUS_FILL else "new"
    return f"rounded=1;whiteSpace=wrap;html=1;fillColor={_STATUS_FILL[status]};strokeColor={_STATUS_STROKE[status]};"


def _sitemap_page(name: str, sitemap: dict[str, Any], number: int) -> _Page:
    """Arbre de haut en bas : les feuilles côte à côte, chaque parent centré au-dessus de ses enfants."""
    page = _Page(name, number)
    next_x = [0.0]
    seen: set[int] = set()

    def place(screen: dict[str, Any], depth: int) -> tuple[str, float] | None:
        if id(screen) in seen:
            return None
        seen.add(id(screen))
        children = [c for c in screen.get("children") or [] if isinstance(c, dict)]
        placed = [p for p in (place(c, depth + 1) for c in children) if p]
        if placed:
            x = (placed[0][1] + placed[-1][1]) / 2
        else:
            x = next_x[0]
            next_x[0] += _SCREEN_W + _GAP_X
        cell = page.vertex(str(screen.get("name") or ""), _screen_style(screen), x, depth * (_SCREEN_H + _GAP_Y), _SCREEN_W, _SCREEN_H)
        for child_id, _ in placed:
            page.edge(cell, child_id, "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=classic;")
        return cell, x

    for root in sitemap.get("roots") or []:
        if isinstance(root, dict):
            place(root, 0)
    globals_ = [g for g in sitemap.get("globals") or [] if isinstance(g, dict)]
    if globals_:
        # Écrans accessibles partout : une colonne à droite, sans lien (c'est ce qui les distingue en retour)
        x = next_x[0] + _GAP_X * 2
        for index, screen in enumerate(globals_):
            page.vertex(str(screen.get("name") or ""), _screen_style(screen), x, index * (_SCREEN_H + 20), _SCREEN_W, _SCREEN_H)
    return page


def mapline_to_drawio(content: bytes) -> tuple[bytes, list[str], list[str]]:
    """Le schéma, ce que chaque document a donné, et les documents laissés de côté."""
    try:
        raw = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NotConvertible("Ce fichier n'est pas un projet Mapline valide (JSON illisible).") from exc
    if not isinstance(raw, dict):
        raise NotConvertible("Ce fichier n'est pas un projet Mapline valide.")
    docs = raw.get("docs") if isinstance(raw.get("docs"), list) else [{"kind": "mission-map"}]
    mxfile = ElementTree.Element("mxfile", host="Convertisseur", type="device")
    report: list[str] = []
    ignored: list[str] = []
    names = {"mission-map": "Carte d'expérience", "persona": "Fiche persona", "persona-links": "Liens personas"}
    for index, doc in enumerate(d for d in docs if isinstance(d, dict)):
        kind = doc.get("kind")
        name = str(doc.get("name") or "").strip()
        if kind == "flow" and isinstance(doc.get("flow"), dict):
            page = _flow_page(name or f"Flow {index + 1}", doc["flow"], len(mxfile) + 1)
            mxfile.append(page.diagram)
            n = sum(1 for c in page.root if c.get("vertex") == "1")
            e = sum(1 for c in page.root if c.get("edge") == "1")
            report.append(f"Flow « {name or 'sans nom'} » : une page draw.io de {_n(n, 'forme', 'formes')} et {_n(e, 'flèche', 'flèches')}.")
        elif kind == "sitemap" and isinstance(doc.get("sitemap"), dict):
            page = _sitemap_page(name or f"Arborescence {index + 1}", doc["sitemap"], len(mxfile) + 1)
            mxfile.append(page.diagram)
            n = sum(1 for c in page.root if c.get("vertex") == "1")
            report.append(f"Arborescence « {name or 'sans nom'} » : une page draw.io de {_n(n, 'écran', 'écrans')}.")
        else:
            ignored.append(f"{names.get(kind, 'Document')} « {name or 'sans nom'} » : pas d'équivalent dans draw.io, non repris. "
                           "Pour le garder, convertissez le projet en Markdown ou en Word.")
    if not len(mxfile):
        raise NotConvertible("Ce projet ne contient ni Flow ni Arborescence : rien à dessiner dans draw.io.")
    ElementTree.indent(mxfile)
    return ElementTree.tostring(mxfile, encoding="unicode").encode("utf-8"), report, ignored


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def extract_drawio(content: bytes, extension: str) -> bytes:
    """Le schéma inclus dans une image exportée de draw.io, en fichier .drawio modifiable."""
    xml_text = xml_from_file(content, extension)
    if xml_text.lstrip().startswith("<mxGraphModel"):
        xml_text = f'<mxfile host="Convertisseur"><diagram name="Page-1">{xml_text}</diagram></mxfile>'
    return xml_text.encode("utf-8")
