"""draw.io ⇄ Carte d'expérience Mapline : lecture en grille, couloirs, et aller-retour sans perte de structure."""
import json

import pytest
from conftest import FIXTURES

from conversions.drawio_mapline import convert, convert_with_pages
from conversions.vers_drawio import mapline_to_drawio
from test_drawio_mapline import compress, edge, file, model, vertex

HEAD = "rounded=0;whiteSpace=wrap;html=1;"
CARD = "rounded=1;whiteSpace=wrap;html=1;"
TEXT = "text;html=1;strokeColor=none;fillColor=none;"


def carte(project, i=0):
    doc = project["docs"][i]
    assert doc["kind"] == "mission-map"
    return doc["map"]


def grille(m):
    """La carte lue comme un tableau : {(persona, étape, colonne de l'étape, alternative): texte}."""
    personas = {p["id"]: p["name"] for p in m["personas"]}
    slots = {slot: (s["title"], k) for s in m["steps"] for k, slot in enumerate(s["slots"])}
    out = {}
    for key, act in m["activities"].items():
        persona, slot, *alt = key.split(":")
        out[(personas[persona], *slots[slot], alt[0] if alt else "")] = act["text"]
    return out


GRILLE_SIMPLE = model([
    # coin vide, phases puis étapes en haut
    vertex("p1", "Avant", HEAD, 200, 0, 360, 40),
    vertex("p2", "Après", HEAD, 580, 0, 180, 40),
    vertex("s1", "Découvrir", HEAD, 200, 60, 180, 40),
    vertex("s2", "Réserver", HEAD, 400, 60, 160, 40),
    vertex("s3", "Venir", HEAD, 580, 60, 180, 40),
    # titres des personas à gauche (textes seuls)
    vertex("h1", "Client&lt;br&gt;Pressé, sur mobile", TEXT, 0, 130, 150, 60),
    vertex("h2", "Agence", TEXT, 0, 260, 150, 60),
    # cartes
    vertex("a", "Cherche une offre", CARD, 210, 130, 150, 60),
    vertex("b", "Compare", CARD, 210, 200, 150, 60),  # sous « Cherche » : alternative de la même case
    vertex("c", "Paie en ligne&lt;br&gt;#irritant #paiement", CARD, 410, 130, 140, 60),
    vertex("d", "Valide ?", "rhombus;whiteSpace=wrap;html=1;", 410, 260, 140, 70),
    vertex("e", "Arrive", CARD, 590, 130, 150, 60),
    edge("x1", "a", "c", "ok"),
    edge("x2", "c", "d", "", "html=1;dashed=1;"),
    edge("x3", "d", "ghost"),
])


def test_grille_simple_compressee():
    project, report = convert(file([("Voyage", GRILLE_SIMPLE)], compressed=True).encode(), ".drawio", mode="map")
    m = carte(project)
    assert [(p["title"], p["span"]) for p in m["phases"]] == [("Avant", 2), ("Après", 1)]
    assert [(s["title"], len(s["slots"])) for s in m["steps"]] == [("Découvrir", 1), ("Réserver", 1), ("Venir", 1)]
    assert [(p["name"], p["role"]) for p in m["personas"]] == [("Client", "Pressé, sur mobile"), ("Agence", "")]
    assert grille(m) == {
        ("Client", "Découvrir", 0, ""): "Cherche une offre",
        ("Client", "Découvrir", 0, "b"): "Compare",
        ("Client", "Réserver", 0, ""): "Paie en ligne",
        ("Agence", "Réserver", 0, ""): "Valide ?",
        ("Client", "Venir", 0, ""): "Arrive",
    }
    acts = {a["text"]: a for a in m["activities"].values()}
    assert acts["Paie en ligne"]["tags"] == ["irritant", "paiement"]
    assert acts["Valide ?"]["kind"] == "choice"
    liens = {(next(t for t, a in acts.items() if a["id"] == l["from"]), next(t for t, a in acts.items() if a["id"] == l["to"])): l for l in m["links"]}
    assert liens[("Cherche une offre", "Paie en ligne")]["label"] == "ok"
    assert liens[("Paie en ligne", "Valide ?")]["style"] == "dashed"
    assert "Carte d'expérience" in report[0] and "2 personas, 3 étapes, 5 cartes, 2 liens" in report[0]
    json.dumps(project)


def test_couloirs_et_colonnes_dans_une_etape():
    lanes = model([
        vertex("t", "Objectif : réserver en 3 minutes", TEXT, 0, 0, 600, 30),
        vertex("s1", "Choisir", HEAD, 160, 50, 380, 40),
        '<mxCell id="pool" value="Parcours" style="swimlane;horizontal=0;html=1;" vertex="1" parent="1">'
        '<mxGeometry x="0" y="110" width="560" height="260" as="geometry"/></mxCell>',
        '<mxCell id="l1" value="Patient" style="swimlane;horizontal=0;html=1;" vertex="1" parent="pool">'
        '<mxGeometry x="20" y="0" width="540" height="130" as="geometry"/></mxCell>',
        '<mxCell id="l2" value="Secrétaire" style="swimlane;horizontal=0;html=1;" vertex="1" parent="pool">'
        '<mxGeometry x="20" y="130" width="540" height="130" as="geometry"/></mxCell>',
        vertex("a", "Choisit un créneau", CARD, 150, 30, 150, 60, parent="l1"),
        vertex("b", "Saisit ses infos", CARD, 340, 30, 150, 60, parent="l1"),
        vertex("c", "Confirme", CARD, 150, 30, 150, 60, parent="l2"),
        edge("x", "a", "b"),
    ])
    m = carte(convert(file([("P", lanes)]).encode(), ".drawio", mode="map")[0])
    assert m["objective"] == "réserver en 3 minutes"
    assert [p["name"] for p in m["personas"]] == ["Patient", "Secrétaire"]
    assert [(s["title"], len(s["slots"])) for s in m["steps"]] == [("Choisir", 2)]
    assert grille(m) == {
        ("Patient", "Choisir", 0, ""): "Choisit un créneau",
        ("Patient", "Choisir", 1, ""): "Saisit ses infos",
        ("Secrétaire", "Choisir", 0, ""): "Confirme",
    }
    assert len(m["links"]) == 1


def test_carte_sans_titres_une_ligne_et_des_colonnes():
    m = carte(convert(file([("P", model([vertex("a", "Un", CARD, 0, 0), vertex("b", "Deux", CARD, 300, 0), edge("x", "a", "b")]))]).encode(), ".drawio", mode="map")[0])
    assert len(m["personas"]) == 1 and [s["title"] for s in m["steps"]] == ["", ""]
    assert sorted(a["text"] for a in m["activities"].values()) == ["Deux", "Un"]


def test_page_sans_carte():
    project, _, pages = convert_with_pages(file([("Vide", model([])), ("P", GRILLE_SIMPLE)]).encode(), ".drawio", mode="map")
    assert len(project["docs"]) == 1 and pages[0].get("empty")
    with pytest.raises(ValueError, match="rien à convertir"):
        convert(file([("Vide", model([]))]).encode(), ".drawio", mode="map")


def test_aller_retour_carte_mapline():
    source = json.loads((FIXTURES / "reservation.mapline").read_text(encoding="utf-8"))
    drawio, rapport, ignores = mapline_to_drawio(json.dumps(source).encode())
    assert rapport[0].startswith("Carte d'expérience « Parcours patient » : une page draw.io de 3 personas, 5 étapes et 11 cartes")
    assert not any("Carte d'expérience" in i and "pas d'équivalent dans draw.io, non repris" in i and "storyboard" not in i for i in ignores)
    retour = convert(drawio, ".drawio", mode="map")[0]
    aller = next(d["map"] for d in source["docs"] if d["kind"] == "mission-map")
    revenu = next(d["map"] for d in retour["docs"] if d["name"] == "Parcours patient")

    def liens(m):
        texte = {a["id"]: a["text"] for a in m["activities"].values()}
        return sorted((texte[l["from"]], texte[l["to"]], l.get("label", ""), l.get("style", "")) for l in m["links"])

    assert revenu["objective"] == aller["objective"]
    assert [(p["title"], p["span"]) for p in revenu["phases"]] == [(p["title"], p["span"]) for p in aller["phases"]]
    assert [(p["name"], p["role"]) for p in revenu["personas"]] == [(p["name"], p["role"]) for p in aller["personas"]]
    assert grille(revenu) == grille(aller)
    assert liens(revenu) == liens(aller)


def test_ancien_fichier_missionmap_en_drawio():
    drawio, rapport, _ = mapline_to_drawio((FIXTURES / "projet-v0.9.missionmap").read_bytes())
    assert b"<mxfile" in drawio and rapport[0].startswith("Carte d'expérience")
