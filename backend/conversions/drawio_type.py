"""Quel document Mapline faire de chaque page draw.io : celui demandé dans le nom de la page (« Parcours [carte] »),
sinon celui que la page laisse reconnaître (mode « Automatique »), sinon celui choisi pour tout le fichier.

Reconnaissance, dans l'ordre :
- Carte d'expérience : des couloirs draw.io (« swimlane », horizontaux ou verticaux) qui contiennent des formes, ou des titres de rangée
  « Phases », « Étapes », « Objectif : … » ;
- Arborescence : des formes reliées par des traits sans pointe, ou un arbre tracé de haut en bas (chaque forme a au
  plus un parent, au moins une a plusieurs enfants, ni losange ni forme de début ou de fin) ;
- Flow : tout le reste.
Ajout de ConvertHub, absent du script de Mapline.
"""
from __future__ import annotations

import re
from xml.etree import ElementTree

from .drawio_mapline import _CHOICE_SHAPES, _TERMINAL_SHAPES, Graph

# Mot entre crochets à la fin du nom de la page → type(s) de document
_TAG = re.compile(r"\s*\[([^\]]+)\]\s*$")
_WORDS = {
    "carte": "map", "carte d'expérience": "map", "carte d’expérience": "map", "map": "map", "mission map": "map",
    "arbo": "sitemap", "arborescence": "sitemap", "sitemap": "sitemap",
    "flow": "flow", "parcours": "flow",
    "flow+arbo": "both", "flow + arbo": "both", "arbo+flow": "both", "flow+arborescence": "both", "both": "both",
}
NOMS = {"map": "Carte d'expérience", "sitemap": "Arborescence", "flow": "Flow", "both": "Flow et Arborescence"}


def page_tag(name: str) -> tuple[str, str | None, str | None]:
    """« Site [arbo] » → (« Site », « sitemap », « [arbo] »). Un mot inconnu entre crochets reste dans le nom."""
    m = _TAG.search(name)
    if not m:
        return name, None, None
    kind = _WORDS.get(re.sub(r"\s+", " ", m.group(1).strip().lower()))
    if kind is None:
        return name, None, None
    return name[:m.start()].strip(), kind, f"[{m.group(1).strip()}]"


def recognize(model: ElementTree.Element, graph: Graph) -> tuple[str, str]:
    """Le type de document que la page laisse reconnaître, et pourquoi (pour le compte rendu)."""
    from .drawio_carte import _ETAPES, _PHASES, _items, _vertical_lanes

    items, _, _ = _items(model)
    for lane in (i for i in items if i.container):
        if any(lane.contains(o) and not o.container for o in items):
            if lane.w >= lane.h:
                return "map", "couloirs de personas"
            if _vertical_lanes(items):
                return "map", "couloirs verticaux de personas"
    if any(_PHASES.match(i.text) or _ETAPES.match(i.text) or re.match(r"^\s*objectifs?\s*:", i.text, re.IGNORECASE) for i in items):
        return "map", "rangées Phases, Étapes ou Objectif"

    links = graph.links
    if links:
        plain = sum(1 for l in links if l.style.keys.get("endArrow") == "none" and l.style.keys.get("startArrow") in (None, "", "none"))
        if plain * 2 >= len(links):
            return "sitemap", "traits sans flèche"
        by_id = {n.id: n for n in graph.nodes}
        parents: dict[str, set[str]] = {}
        children: dict[str, set[str]] = {}
        for l in links:
            parents.setdefault(l.target, set()).add(l.source)
            children.setdefault(l.source, set()).add(l.target)
        tree = all(len(p) == 1 for p in parents.values()) and any(len(c) >= 2 for c in children.values())
        downward = all(by_id[l.target].cy > by_id[l.source].cy + 10 for l in links)
        flow_shapes = any(_CHOICE_SHAPES.fullmatch(n.style.shape) or _CHOICE_SHAPES.fullmatch(n.style.base)
                          or _TERMINAL_SHAPES.fullmatch(n.style.shape) or _TERMINAL_SHAPES.fullmatch(n.style.base)
                          for n in graph.nodes)
        if tree and downward and not flow_shapes:
            return "sitemap", "arbre tracé de haut en bas"
    return "flow", ""  # le cas ordinaire : pas besoin de l'expliquer
