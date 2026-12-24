"""Vers draw.io : un projet Mapline (cartes d'expérience, Flows et Arborescences) devient un schéma .drawio ; une
image exportée de draw.io avec le schéma inclus (.drawio.png, .drawio.svg) rend son schéma modifiable.

Chaque carte d'expérience, Flow et Arborescence du projet devient une page draw.io, nommée comme le document. Les
fiches personas n'ont pas d'équivalent dans draw.io : elles sont signalées et laissées de côté. Le schéma produit
se reconvertit en .mapline sans perte de structure (grille de la carte, types de cartes, sens des flèches, arbre).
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


# Carte d'expérience : colonne des personas à gauche, rangées Objectif / Phases / Étapes en haut, une case par
# persona et par colonne d'étape. Les titres de ligne « Objectif », « Phases », « Étapes » guident la lecture retour.
_HEAD_W, _SLOT_W, _CARD_W, _CARD_H, _CARD_GAP, _ROW_H = 170, 180, 150, 60, 16, 44
_PALETTE = [("#2F55D4", "#EDF1FC"), ("#C2410C", "#FDF0E8"), ("#0F766E", "#E7F4F2"), ("#7E22CE", "#F4ECFB"),
            ("#A16207", "#FBF4E2"), ("#BE185D", "#FCEBF3")]  # PERSONA_PALETTE de Mapline
_HEADER = "rounded=0;whiteSpace=wrap;html=1;fillColor=#E1E4F0;strokeColor=#9AA0B8;fontStyle=1;"
_ROW_TITLE = "text;html=1;align=left;verticalAlign=middle;fontStyle=1;fontColor=#555555;"


def _map_page(name: str, blueprint: dict[str, Any], number: int) -> tuple[_Page, dict[str, int], list[str]]:
    page = _Page(name, number)
    steps = [s for s in blueprint.get("steps") or [] if isinstance(s, dict)]
    personas = [p for p in blueprint.get("personas") or [] if isinstance(p, dict)]
    activities = blueprint.get("activities") if isinstance(blueprint.get("activities"), dict) else {}
    styles = blueprint.get("styles") if isinstance(blueprint.get("styles"), dict) else {}
    slots = [(i, str(slot)) for i, s in enumerate(steps) for slot in (s.get("slots") or [f"{s.get('id')}-0"])]
    slot_x = {slot: _HEAD_W + 20 + n * _SLOT_W for n, (_, slot) in enumerate(slots)}
    width = _HEAD_W + 20 + len(slots) * _SLOT_W
    y = 0.0
    objective = str(blueprint.get("objective") or "").strip()
    if objective:
        page.vertex(f"Objectif : {objective}", "text;html=1;align=left;verticalAlign=middle;fontStyle=1;fontSize=14;", 0, y, width, 36)
        y += 50

    # Phases au-dessus de leurs étapes, puis les étapes au-dessus de leurs colonnes
    phases = [p for p in blueprint.get("phases") or [] if isinstance(p, dict)]
    if phases and (len(phases) > 1 or str(phases[0].get("title") or "").strip()):
        page.vertex("Phases", _ROW_TITLE, 0, y, _HEAD_W, _ROW_H)
        start = 0
        for phase in phases:
            span = max(1, int(phase.get("span") or 1))
            covered = [x for i, slot in slots if start <= i < start + span for x in [slot_x[slot]]]
            start += span
            if covered:
                page.vertex(str(phase.get("title") or ""), _HEADER, min(covered), y, max(covered) + _SLOT_W - 20 - min(covered), _ROW_H)
        y += _ROW_H + 12
    page.vertex("Étapes", _ROW_TITLE, 0, y, _HEAD_W, _ROW_H)
    for i, step in enumerate(steps):
        xs = [slot_x[slot] for j, slot in slots if j == i]
        if xs:
            page.vertex(str(step.get("title") or ""), _HEADER.replace("#E1E4F0", "#F1F2F8"), min(xs), y, max(xs) + _SLOT_W - 20 - min(xs), _ROW_H)
    y += _ROW_H + 20

    # Une ligne par persona ; les alternatives d'une case l'une sous l'autre
    def cell_cards(persona_id: str, slot: str) -> list[dict[str, Any]]:
        key = f"{persona_id}:{slot}"
        alts = sorted((k for k in activities if k.startswith(key + ":b")), key=lambda k: int(k[len(key) + 2:] or 1))
        return [activities[k] for k in [key, *alts] if isinstance(activities.get(k), dict)]

    ids: dict[str, str] = {}
    count = 0
    for n, persona in enumerate(personas):
        stack = max([len(cell_cards(str(persona.get("id")), slot)) for _, slot in slots] + [1])
        height = stack * (_CARD_H + _CARD_GAP) + _CARD_GAP
        color = persona.get("color") if isinstance(persona.get("color"), int) else n
        stroke, fill = _PALETTE[color % len(_PALETTE)]
        title = "<b>" + html.escape(str(persona.get("name") or ""), quote=False) + "</b>"
        if str(persona.get("role") or "").strip():
            title += "<br>" + _label(str(persona["role"]))
        # Persona logiciel : coins moins arrondis, et persona=system pour la lecture retour
        shape = "rounded=1;arcSize=6;persona=system;" if persona.get("system") is True else "rounded=1;"
        page.vertex("", f"{shape}whiteSpace=wrap;html=1;align=left;spacingLeft=10;fillColor={fill};strokeColor={stroke};", 0, y, _HEAD_W, height)
        page.root[-1].set("value", title)  # étiquette déjà en HTML : le nom en gras, le rôle dessous
        for _, slot in slots:
            for k, card in enumerate(cell_cards(str(persona.get("id")), slot)):
                text = str(card.get("text") or "")
                tags = [t for t in card.get("tags") or [] if isinstance(t, str) and t.strip()]
                if tags:
                    text += "\n" + " ".join(f"#{t.strip()}" for t in tags)
                style = _SHAPES["choice"] if card.get("kind") == "choice" else _SHAPES["activity"]
                custom = styles.get(f"act:{card.get('id')}") if isinstance(styles.get(f"act:{card.get('id')}"), dict) else {}
                for key_, drawio_key in (("bg", "fillColor"), ("bc", "strokeColor"), ("color", "fontColor")):
                    if isinstance(custom.get(key_), str):
                        style = _set(style, drawio_key, custom[key_])
                if custom.get("weight") == 700:
                    style = _set(style, "fontStyle", "1")
                ids[str(card.get("id"))] = page.vertex(text, style, slot_x[slot], y + _CARD_GAP + k * (_CARD_H + _CARD_GAP), _CARD_W, _CARD_H)
                count += 1
        y += height + 10
    links = 0
    for link in blueprint.get("links") or []:
        if isinstance(link, dict) and str(link.get("from")) in ids and str(link.get("to")) in ids:
            page.edge(ids[str(link["from"])], ids[str(link["to"])], _edge_style(link), str(link.get("label") or ""))
            links += 1
    lost = []
    if any(isinstance(s, dict) and (s.get("img") or str(s.get("text") or "").strip()) for s in (blueprint.get("scenes") or {}).values()):
        lost.append("les images et textes du storyboard")
    if any(isinstance(r, dict) and any(str(v).strip() for v in (r.get("cells") or {}).values()) for r in blueprint.get("textRows") or []):
        lost.append("les lignes de texte sous les personas")
    if any(isinstance(a, dict) and str(a.get("note") or "").strip() for a in activities.values()):
        lost.append("les notes des cartes")
    if blueprint.get("dividers"):
        lost.append("les lignes de séparation")
    return page, {"personas": len(personas), "steps": len(steps), "cards": count, "links": links}, lost


def _edge_style(link: dict[str, Any]) -> str:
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
    return style


def mapline_to_drawio(content: bytes) -> tuple[bytes, list[str], list[str]]:
    """Le schéma, ce que chaque document a donné, et les documents laissés de côté."""
    try:
        raw = json.loads(content.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NotConvertible("Ce fichier n'est pas un projet Mapline valide (JSON illisible).") from exc
    if not isinstance(raw, dict):
        raise NotConvertible("Ce fichier n'est pas un projet Mapline valide.")
    if isinstance(raw.get("docs"), list):
        docs = raw["docs"]
    else:  # ancien fichier .missionmap : la carte elle-même
        docs = [{"kind": "mission-map", "name": str(raw.get("title") or ""), "map": raw}]
    mxfile = ElementTree.Element("mxfile", host="ConvertHub", type="device")
    report: list[str] = []
    ignored: list[str] = []
    names = {"mission-map": "Carte d'expérience", "persona": "Fiche persona", "persona-links": "Liens personas"}
    for index, doc in enumerate(d for d in docs if isinstance(d, dict)):
        kind = doc.get("kind")
        name = str(doc.get("name") or "").strip()
        if kind == "flow" and isinstance(doc.get("flow"), dict):
            page = _flow_page(f"{name or f'Flow {index + 1}'} [flow]", doc["flow"], len(mxfile) + 1)
            mxfile.append(page.diagram)
            n = sum(1 for c in page.root if c.get("vertex") == "1")
            e = sum(1 for c in page.root if c.get("edge") == "1")
            report.append(f"Flow « {name or 'sans nom'} » : une page draw.io de {_n(n, 'forme', 'formes')} et {_n(e, 'flèche', 'flèches')}.")
        elif kind == "sitemap" and isinstance(doc.get("sitemap"), dict):
            page = _sitemap_page(f"{name or f'Arborescence {index + 1}'} [arbo]", doc["sitemap"], len(mxfile) + 1)
            mxfile.append(page.diagram)
            n = sum(1 for c in page.root if c.get("vertex") == "1")
            report.append(f"Arborescence « {name or 'sans nom'} » : une page draw.io de {_n(n, 'écran', 'écrans')}.")
        elif kind == "mission-map" and isinstance(doc.get("map"), dict) and isinstance(doc["map"].get("steps"), list):
            page, counts, lost = _map_page(f"{name or f'Carte {index + 1}'} [carte]", doc["map"], len(mxfile) + 1)
            mxfile.append(page.diagram)
            report.append(f"Carte d'expérience « {name or 'sans nom'} » : une page draw.io de {_n(counts['personas'], 'persona', 'personas')}, "
                          f"{_n(counts['steps'], 'étape', 'étapes')} et {_n(counts['cards'], 'carte', 'cartes')}.")
            if lost:
                ignored.append(f"Carte d'expérience « {name or 'sans nom'} » : {', '.join(lost)} n'ont pas d'équivalent dans draw.io, "
                               "non repris. Pour les garder, convertissez le projet en Markdown ou en Word.")
        else:
            ignored.append(f"{names.get(kind, 'Document')} « {name or 'sans nom'} » : pas d'équivalent dans draw.io, non repris. "
                           "Pour le garder, convertissez le projet en Markdown ou en Word.")
    if not len(mxfile):
        raise NotConvertible("Ce projet ne contient ni carte d'expérience, ni Flow, ni Arborescence : rien à dessiner dans draw.io.")
    ElementTree.indent(mxfile)
    return ElementTree.tostring(mxfile, encoding="unicode").encode("utf-8"), report, ignored


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def extract_drawio(content: bytes, extension: str) -> bytes:
    """Le schéma inclus dans une image exportée de draw.io, en fichier .drawio modifiable."""
    xml_text = xml_from_file(content, extension)
    if xml_text.lstrip().startswith("<mxGraphModel"):
        xml_text = f'<mxfile host="ConvertHub"><diagram name="Page-1">{xml_text}</diagram></mxfile>'
    return xml_text.encode("utf-8")
