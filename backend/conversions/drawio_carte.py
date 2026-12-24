"""Une page draw.io dessinée comme une carte d'expérience devient une Carte d'expérience Mapline (mission map).

La page est lue comme une grille :
- les personas sont les lignes : couloirs draw.io (« swimlane »), grandes bandes horizontales qui contiennent des
  cartes, ou à défaut les titres posés dans la colonne de gauche ;
- au-dessus des personas, les rangées de titres : la dernière donne les étapes, celle d'avant les phases, et ce qui
  reste au-dessus l'objectif. Des titres de ligne « Objectif », « Phases », « Étapes » dans la colonne de gauche
  fixent le rôle de leur rangée ;
- les cartes posées dans une case (persona × étape) sont les activités ; plusieurs cartes côte à côte dans une
  étape ouvrent des colonnes, plusieurs cartes l'une sous l'autre dans une case sont des alternatives ; un losange
  est un point de décision ; une dernière ligne faite de « #mot » donne les étiquettes ;
- les flèches entre cartes sont les liens de la carte ;
- des couloirs verticaux (les personas en colonnes, les étapes qui descendent) se lisent de la même façon, la page
  tournée d'un quart de tour : les titres de gauche donnent alors les phases et les étapes ;
- un couloir qui nomme un logiciel ou un système (« Agenda en ligne », « Logiciel de caisse », « CRM »…) donne un
  persona logiciel, dessiné en carré arrondi dans Mapline.

Le format produit est celui de Mapline (src/model/types.ts : Blueprint, MissionMapDoc).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from xml.etree import ElementTree

from .drawio_mapline import (
    Cell, Style, _bands, _cells, _is_caption, _is_container, _luminance, _median, _side_of, _visible_on_white,
    hex_color, label_text, uid,
)

PERSONA_COLORS = 6  # taille de PERSONA_PALETTE dans Mapline

_OBJECTIF = re.compile(r"^\s*objectifs?\s*:?\s*", re.IGNORECASE)
_PHASES = re.compile(r"^\s*phases?\s*:?\s*$", re.IGNORECASE)
_ETAPES = re.compile(r"^\s*([ée]tapes?|steps?)\s*:?\s*$", re.IGNORECASE)
_PERSONAS = re.compile(r"^\s*(personas?|acteurs?|r[ôo]les?)\s*:?\s*$", re.IGNORECASE)
_TAGS = re.compile(r"^(#\S+)(\s+#\S+)*$")
_CHOICE = re.compile(r"rhombus|mxgraph\.flowchart\.decision")
# Un persona qui est un logiciel ou un système plutôt qu'une personne (Persona.system dans Mapline)
_SYSTEM = re.compile(
    r"\b(logiciels?|syst[èe]mes?|systems?|software|applis?|applications?|apps?|outils?|plate-?formes?|platforms?|api|"
    r"crm|erp|sirh|serveurs?|servers?|bots?|chatbots?|back-?office|bases? de donn[ée]es|databases?|agenda en ligne|"
    r"site web|site internet|website|portail|portal|intranet|extranet)\b", re.IGNORECASE)


@dataclass
class Item:
    id: str
    text: str
    style: Style
    x: float
    y: float
    w: float
    h: float
    container: bool
    caption: bool
    connected: bool

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    def contains(self, other: "Item") -> bool:
        """Le centre de l'autre forme est dedans (une carte dans un couloir)."""
        return other is not self and self.x <= other.cx <= self.x + self.w and self.y <= other.cy <= self.y + self.h

    def encloses(self, other: "Item") -> bool:
        """L'autre forme est entièrement dedans, et plus petite (un couloir dans un bassin)."""
        return (other is not self and self.x <= other.x and self.y <= other.y and other.x + other.w <= self.x + self.w
                and other.y + other.h <= self.y + self.h and other.w * other.h < self.w * self.h)


@dataclass
class Lane:
    name: str
    role: str
    top: float
    bottom: float
    item: Item | None = None


def _transposed(item: Item) -> Item:
    """La forme vue après un quart de tour de la page (x ↔ y) : des couloirs verticaux deviennent horizontaux."""
    return Item(item.id, item.text, item.style, item.y, item.x, item.h, item.w, item.container, item.caption, item.connected)


def _vertical_lanes(items: list[Item]) -> bool:
    """La page a des couloirs verticaux qui contiennent des formes, et aucun couloir horizontal."""
    def holds(lane: Item) -> bool:
        return any(lane.contains(o) and not o.container for o in items)
    wide = [i for i in items if i.container and i.w >= i.h and holds(i)]
    tall = [i for i in items if i.container and i.h > i.w and holds(i)]
    return not wide and len(tall) >= 2


def is_system(name: str, role: str = "", style: Style | None = None) -> bool:
    """Le couloir nomme un logiciel ou un système, ou a été dessiné comme tel par ConvertHub (persona=system)."""
    if style is not None and style.keys.get("persona") == "system":
        return True
    return bool(_SYSTEM.search(name) or _SYSTEM.search(role))


def _items(model: ElementTree.Element) -> tuple[list[Item], list[Cell], dict[str, str]]:
    """Les formes de la page en positions absolues, les flèches, et les textes posés sur les flèches."""
    cells = _cells(model)
    by_id = {c.id: c for c in cells}
    root_id = next((c.id for c in cells if c.parent is None), None)

    def absolute(c: Cell) -> tuple[float, float]:
        x, y, seen, cur = c.geo.x, c.geo.y, set(), c
        while True:
            p = by_id.get(cur.parent) if cur.parent is not None else None
            if p is None or not p.vertex or p.id in seen or p.parent is None or p.id == root_id:
                return x, y
            seen.add(p.id)
            x, y, cur = x + p.geo.x, y + p.geo.y, p
    edges = [c for c in cells if c.edge]
    edge_ids = {e.id for e in edges}
    connected = {end for e in edges for end in (e.source, e.target) if end}
    parents = {c.parent for c in cells if c.vertex and c.parent not in edge_ids}
    items, edge_labels = [], {}
    for c in cells:
        if c.vertex and c.parent in edge_ids:
            text = label_text(c.value, c.style.keys.get("html") == "1")
            if text:
                edge_labels[c.parent] = " ".join(t for t in (edge_labels.get(c.parent), text) if t)
            continue
        if not c.vertex:
            continue
        x, y = absolute(c)
        items.append(Item(c.id, label_text(c.value, c.style.keys.get("html") == "1"), c.style, x, y, c.geo.w or 120,
                          c.geo.h or 60, _is_container(c, c.id in parents), _is_caption(c), c.id in connected))
    return items, edges, edge_labels


def _first_line(text: str) -> tuple[str, str]:
    lines = [l for l in text.split("\n") if l.strip()]
    return (lines[0], "\n".join(lines[1:])) if lines else ("", "")


def _card_text(text: str) -> tuple[str, list[str]]:
    """« Choisit un créneau\\n#irritant #mobile » → le texte et ses étiquettes."""
    lines = text.split("\n")
    if len(lines) > 1 and _TAGS.match(lines[-1].strip()):
        return "\n".join(lines[:-1]).strip(), [t[1:] for t in lines[-1].split()]
    return text, []


def _box_style(style: Style) -> dict[str, Any]:
    """Les couleurs d'une forme draw.io, comme pour les cartes d'un Flow."""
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
    if k.get("fontStyle") and int(float(k["fontStyle"])) & 1:
        s["weight"] = 700
    return s


_TURN = {"left": "top", "top": "left", "right": "bottom", "bottom": "right"}


def _link(edge: Cell, source: str, target: str, label: str, colors: bool, turned: bool = False) -> dict[str, Any]:
    k = edge.style.keys
    link: dict[str, Any] = {"id": uid(), "from": source, "to": target}
    if label:
        link["label"] = label
    if k.get("dashed") == "1":
        link["style"] = "dotted" if re.fullmatch(r"\s*[0-2](\s+[0-4])?\s*", k.get("dashPattern", "")) else "dashed"
    color = _visible_on_white(hex_color(k.get("strokeColor"))) if colors else None
    if color and color != "#000000":
        link["color"] = color
    from_side, to_side = _side_of(k.get("exitX"), k.get("exitY")), _side_of(k.get("entryX"), k.get("entryY"))
    if k.get("endArrow") in ("none", "") and k.get("startArrow") not in (None, "", "none"):
        link["from"], link["to"] = target, source
        from_side, to_side = to_side, from_side
    if turned:
        from_side, to_side = _TURN.get(from_side or ""), _TURN.get(to_side or "")
    if from_side:
        link["fromSide"] = from_side
    if to_side:
        link["toSide"] = to_side
    return link


def _lanes(items: list[Item], small_w: float) -> list[Lane]:
    """Les lignes des personas dessinées en couloirs ou en bandes ; le titre d'une bande sans texte est la forme
    posée à sa gauche, avant toutes les autres."""
    swimlanes = [i for i in items if i.container and i.w >= i.h]
    inner = [s for s in swimlanes if not any(s.encloses(o) for o in swimlanes)]
    if inner:
        chosen = inner
    else:
        chosen = [i for i in items if not i.container and not i.caption and i.w >= i.h and i.w > 2.5 * small_w
                  and sum(1 for o in items if i.contains(o) and not o.container) >= 2]
        chosen = [c for c in chosen if not any(o.encloses(c) for o in chosen)]
    lanes = []
    for item in sorted(chosen, key=lambda i: i.y):
        name, role = _first_line(item.text)
        lane = Lane(name, role, item.y, item.y + item.h, item)
        lanes.append(lane)
    return lanes


def _assign(value: float, ranges: list[tuple[float, float]]) -> int:
    """L'indice de l'intervalle qui contient la valeur, ou du plus proche."""
    best, distance = 0, float("inf")
    for i, (a, b) in enumerate(ranges):
        d = 0 if a <= value <= b else min(abs(value - a), abs(value - b))
        if d < distance:
            best, distance = i, d
    return best


def to_mission_map(model: ElementTree.Element, colors: bool = True) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """La page en Blueprint Mapline, et ce qu'elle a donné (pour le compte rendu)."""
    items, edges, edge_labels = _items(model)
    info: dict[str, Any] = {"skipped": [], "dangling": 0}
    turned = _vertical_lanes(items)
    if turned:
        items = [_transposed(i) for i in items]
        info["vertical"] = True
    visible = [i for i in items if not i.container or i.text]
    if not visible:
        return None, info
    plain = [i for i in items if not i.container and not i.caption]
    small_w = _median([i.w for i in plain]) or 120
    small_h = _median([i.h for i in plain]) or 60
    lanes = _lanes(items, small_w)
    lane_items = {l.item.id for l in lanes if l.item}
    used: set[str] = set(lane_items)

    # Bandes sans titre : la forme la plus à gauche, seule et non reliée, leur donne le nom du persona.
    for lane in lanes:
        if lane.name or lane.item is None:
            continue
        inside = sorted((o for o in items if lane.item.contains(o) and o.id not in used and not o.container), key=lambda o: o.x)
        if len(inside) >= 2 and not inside[0].connected and inside[0].x + inside[0].w <= inside[1].x + 1:
            lane.name, lane.role = _first_line(inside[0].text)
            used.add(inside[0].id)

    # Tout ce qui n'est pas une ligne de persona, rangé en rangées.
    others = [i for i in items if i.id not in used and not (i.container and not i.text)]
    col_tol = max(30, small_w * 0.5)
    col0: set[str] = set()
    if not lanes and others:
        left = _bands([i.x for i in others], col_tol)
        first = [i for i in others if left[i.x] == 0]
        if first and len(first) < len(others) and not any(i.connected for i in first):
            col0 = {i.id for i in first}
    top_of_lanes = lanes[0].top if lanes else None
    above = [i for i in others if top_of_lanes is None or i.cy < top_of_lanes]
    rows = _bands([i.cy for i in above], max(20, small_h * 0.5))
    by_row: dict[int, list[Item]] = {}
    for i in above:
        by_row.setdefault(rows[i.cy], []).append(i)

    header_rows: list[tuple[str | None, list[Item]]] = []  # (rôle imposé par un titre de ligne, formes)
    persona_heads: list[Item] = []
    for index in sorted(by_row):
        row = by_row[index]
        heads = [i for i in row if i.id in col0]
        rest = [i for i in row if i.id not in col0]
        # Un titre de ligne (« Objectif : … », « Phases », « Étapes », « Personas ») fixe le rôle de sa rangée
        label = next((h for h in heads + rest if _OBJECTIF.match(h.text) or _PHASES.match(h.text) or _ETAPES.match(h.text)
                      or (h in heads and _PERSONAS.match(h.text))), None)
        if label is not None and label in rest:
            rest = [i for i in rest if i is not label]
        if persona_heads:
            persona_heads += heads
            continue
        if label is not None and not _PERSONAS.match(label.text):
            role = "objective" if _OBJECTIF.match(label.text) else "phases" if _PHASES.match(label.text) else "steps"
            if role == "objective" and _OBJECTIF.sub("", label.text, count=1).strip():
                rest = [label] + rest  # « Objectif : … » porte l'objectif lui-même
            used.add(label.id)
            header_rows.append((role, rest))
        elif label is not None:  # titre « Personas » au-dessus de la colonne
            used.add(label.id)
            persona_heads += [h for h in heads if h is not label]
        elif lanes or (not heads and not any(i.connected for i in rest)):
            header_rows.append((None, rest))
        elif heads and not rest and not header_rows:
            header_rows.append(("objective", heads))
        else:
            persona_heads += heads

    # Rôle des rangées de titres : de bas en haut, étapes, phases, puis objectif.
    roles: dict[str, list[Item]] = {"objective": [], "phases": [], "steps": []}
    fixed = {r for r, _ in header_rows if r}
    missing = [r for r in ("steps", "phases") if r not in fixed]
    for role, row in reversed(header_rows):
        if role is None:
            role = missing.pop(0) if missing else "objective"
        roles[role] = row + roles[role] if role == "objective" else roles[role] + row
    for row in roles.values():
        used.update(i.id for i in row)
    if not roles["objective"]:  # le titre du bassin (pool) qui contient les couloirs
        pools = [i for i in items if i.container and i.text and i.id not in lane_items and any(i.encloses(l.item) for l in lanes if l.item)]
        roles["objective"] = pools[:1]
    objective = " ".join(_OBJECTIF.sub("", i.text, count=1).strip() for i in sorted(roles["objective"], key=lambda i: (i.y, i.x)) if i.text).strip()
    step_heads = sorted(roles["steps"], key=lambda i: i.x)
    phase_heads = sorted(roles["phases"], key=lambda i: i.x)

    # Lignes des personas, sans couloirs : chaque titre de gauche jusqu'au suivant.
    if not lanes:
        heads = sorted({i.id: i for i in persona_heads}.values(), key=lambda i: i.y)
        used.update(i.id for i in heads)
        for n, head in enumerate(heads):
            name, role = _first_line(head.text)
            bottom = heads[n + 1].y if n + 1 < len(heads) else float("inf")
            lanes.append(Lane(name, role, head.y, bottom, head))
        if not lanes:
            lanes.append(Lane("", "", float("-inf"), float("inf")))
        else:  # une carte un peu plus haute que le premier titre reste dans sa ligne
            lanes[0].top = min([lanes[0].top] + [i.cy for i in others if i.id not in used])

    # Les cartes : ce qui reste dans les lignes des personas.
    cards: list[tuple[int, Item]] = []
    lane_ranges = [(l.top, l.bottom) for l in lanes]
    for i in items:
        if i.id in used or i.container:
            continue
        if i.caption or (not i.text and not _CHOICE.fullmatch(i.style.shape)):
            if i.text:
                info["skipped"].append(i.text.split("\n")[0])
            continue
        inside = [n for n, (a, b) in enumerate(lane_ranges) if a <= i.cy <= b]
        if not inside:
            info["skipped"].append(i.text.split("\n")[0])
            continue
        cards.append((inside[0], i))
    if not cards:
        info["empty"] = True
        return None, info

    # Étapes : les titres de la rangée des étapes, ou à défaut des colonnes de cartes ; dans une étape, une colonne
    # (slot) par alignement de cartes.
    card_w = _median([c.w for _, c in cards]) or small_w
    if step_heads:
        ranges = [(h.x, h.x + h.w) for h in step_heads]
        steps = [{"id": uid(), "title": h.text.replace("\n", " "), "slots": []} for h in step_heads]
    else:
        columns = _bands([c.cx for _, c in cards], max(30, card_w * 0.5))
        count = max(columns.values()) + 1
        steps = [{"id": uid(), "title": "", "slots": []} for _ in range(count)]
        xs = [[c.cx for _, c in cards if columns[c.cx] == n] for n in range(count)]
        ranges = [(min(v), max(v)) for v in xs]
    by_step: dict[int, list[tuple[int, Item]]] = {}
    for lane, card in cards:
        by_step.setdefault(_assign(card.cx, ranges), []).append((lane, card))
    activities: dict[str, dict[str, Any]] = {}
    styles: dict[str, dict[str, Any]] = {}
    ids: dict[str, str] = {}
    personas = []
    for n, l in enumerate(lanes):
        persona: dict[str, Any] = {"id": uid(), "name": l.name, "role": l.role, "color": n % PERSONA_COLORS}
        if is_system(l.name, l.role, l.item.style if l.item else None):
            persona["system"] = True
        personas.append(persona)
    for n, step in enumerate(steps):
        placed = by_step.get(n, [])
        if not placed:
            step["slots"] = [uid()]
            continue
        slot_of = _bands([c.cx for _, c in placed], max(30, card_w * 0.5))
        step["slots"] = [uid() for _ in range(max(slot_of.values()) + 1)]
        cells: dict[tuple[int, int], list[Item]] = {}
        for lane, card in placed:
            cells.setdefault((lane, slot_of[card.cx]), []).append(card)
        for (lane, slot), group in cells.items():
            key = f"{personas[lane]['id']}:{step['slots'][slot]}"
            for k, card in enumerate(sorted(group, key=lambda c: c.y)):
                text, tags = _card_text(card.text)
                activity: dict[str, Any] = {"id": uid(), "text": text}
                if tags:
                    activity["tags"] = tags
                if _CHOICE.fullmatch(card.style.shape) or _CHOICE.fullmatch(card.style.base):
                    activity["kind"] = "choice"
                activities[key if k == 0 else f"{key}:b{k if k > 1 else ''}"] = activity
                ids[card.id] = activity["id"]
                if colors and (s := _box_style(card.style)):
                    styles[f"act:{activity['id']}"] = s

    # Phases : chaque étape va sous la phase au-dessus d'elle (ou la plus proche), dans l'ordre.
    if phase_heads:
        phase_ranges = [(h.x, h.x + h.w) for h in phase_heads]
        spans = [0] * len(phase_heads)
        last = 0
        for n in range(len(steps)):
            center = (ranges[n][0] + ranges[n][1]) / 2
            last = max(last, _assign(center, phase_ranges))
            spans[last] += 1
        phases = [{"id": uid(), "title": h.text.replace("\n", " "), "span": s} for h, s in zip(phase_heads, spans) if s]
        info["skipped"] += [h.text for h, s in zip(phase_heads, spans) if not s and h.text]
    else:
        phases = [{"id": uid(), "title": "", "span": len(steps)}]

    # Liens entre cartes, sans doublons.
    links, seen = [], set()
    for e in edges:
        if e.source not in ids or e.target not in ids:
            info["dangling"] += 1
            continue
        source, target = ids[e.source], ids[e.target]
        if source == target or (source, target) in seen:
            continue
        seen.add((source, target))
        label = " ".join(t for t in (label_text(e.value, e.style.keys.get("html") == "1"), edge_labels.get(e.id)) if t)
        links.append(_link(e, source, target, label, colors, turned))

    blueprint = {
        "objective": objective, "phases": phases, "steps": steps, "personas": personas, "activities": activities,
        "scenes": {}, "links": links, "dividers": [], "tagColors": {}, "styles": styles, "storyboard": False,
        "textRows": [],
    }
    info["map"] = {"personas": len(personas), "steps": len(steps), "cards": len(activities), "links": len(links),
                   "systems": sum(1 for p in personas if p.get("system"))}
    return blueprint, info
