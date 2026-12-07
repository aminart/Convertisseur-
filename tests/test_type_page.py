"""Un type de document par page draw.io : mode « Automatique » et type demandé entre crochets dans le nom de la page."""
import pytest

from conversions.drawio_mapline import convert_with_pages
from conversions.drawio_type import page_tag
from test_carte import CARD, GRILLE_SIMPLE, HEAD
from test_drawio_mapline import FLOWCHART, edge, file, model, vertex

LIGNE = "endArrow=none;html=1;"
ARBO_TRAITS = model([
    vertex("h", "Accueil", "html=1;", 200, 0),
    vertex("a", "Compte", "html=1;", 300, 100),
    vertex("b", "Catalogue", "html=1;", 100, 100),
    edge("x", "h", "a", "", LIGNE),
    edge("y", "h", "b", "", LIGNE),
])
ARBO_FLECHES = model([
    vertex("h", "Accueil", "html=1;", 200, 0),
    vertex("a", "Compte", "html=1;", 300, 100),
    vertex("b", "Catalogue", "html=1;", 100, 100),
    vertex("b1", "Produit", "html=1;", 100, 200),
    edge("x", "h", "a"), edge("y", "h", "b"), edge("z", "b", "b1"),
])
COULOIRS = model([
    vertex("s1", "Choisir", HEAD, 160, 0, 380, 40),
    '<mxCell id="l1" value="Patient" style="swimlane;horizontal=0;html=1;" vertex="1" parent="1">'
    '<mxGeometry x="0" y="60" width="560" height="130" as="geometry"/></mxCell>',
    vertex("a", "Choisit un créneau", CARD, 150, 30, 150, 60, parent="l1"),
])
TITRES = model([
    vertex("t", "Phases", "text;html=1;", 0, 0, 150, 40),
    vertex("p", "Avant", HEAD, 200, 0, 180, 40),
    vertex("u", "Étapes", "text;html=1;", 0, 60, 150, 40),
    vertex("s", "Chercher", HEAD, 200, 60, 180, 40),
    vertex("c", "Client", "text;html=1;", 0, 130, 150, 60),
    vertex("a", "Cherche une offre", CARD, 210, 130, 150, 60),
])


def convertir(pages, mode="auto"):
    project, report, details = convert_with_pages(file(pages).encode(), ".drawio", mode=mode)
    return [(d["kind"], d["name"]) for d in project["docs"]], report, details


@pytest.mark.parametrize("nom, attendu", [
    ("Site [arbo]", ("Site", "sitemap", "[arbo]")),
    ("Voyage  [ Carte ]", ("Voyage", "map", "[Carte]")),
    ("Achat [flow + arbo]", ("Achat", "both", "[flow + arbo]")),
    ("Achat [Flow+Arborescence]", ("Achat", "both", "[Flow+Arborescence]")),
    ("Brouillon [v2]", ("Brouillon [v2]", None, None)),
    ("[arbo] Site", ("[arbo] Site", None, None)),
])
def test_type_entre_crochets(nom, attendu):
    assert page_tag(nom) == attendu


def test_mode_automatique_page_par_page():
    docs, report, details = convertir([
        ("Parcours", FLOWCHART), ("Site", ARBO_TRAITS), ("Arbre", ARBO_FLECHES), ("Rendez-vous", COULOIRS), ("Voyage", TITRES),
    ])
    assert docs == [("flow", "Parcours"), ("sitemap", "Site"), ("sitemap", "Arbre"), ("mission-map", "Rendez-vous"), ("mission-map", "Voyage")]
    assert [d.get("raison") for d in details] == [
        None, "reconnue : traits sans flèche", "reconnue : arbre tracé de haut en bas",
        "reconnue : couloirs de personas", "reconnue : rangées Phases, Étapes ou Objectif",
    ]
    assert report[1] == ("Page « Site » → Arborescence : 3 écrans dans l'arbre, 0 écran(s) global(aux) "
                         "[Arborescence, reconnue : traits sans flèche].")


def test_crochets_passent_avant_le_mode_choisi():
    # sans crochets, une grille sans titres ni couloirs reste un Flow en automatique
    assert convertir([("Voyage", GRILLE_SIMPLE)])[0] == [("flow", "Voyage")]
    docs, _, details = convertir([("Voyage [carte]", GRILLE_SIMPLE), ("Site [flow+arbo]", ARBO_TRAITS), ("Parcours", FLOWCHART)], mode="sitemap")
    assert docs == [("mission-map", "Voyage"), ("flow", "Site"), ("sitemap", "Site"), ("sitemap", "Parcours")]
    assert details[0]["raison"] == "demandé par [carte] dans le nom" and "raison" not in details[2]


def test_page_unique_nommee_avec_crochets():
    docs, _, _ = convertir([("Page-1 [arbo]", ARBO_FLECHES)])
    assert docs == [("sitemap", "")]


def test_phrases_de_l_interface(client):
    r = client.post("/api/convertir", files={"fichier": ("p.drawio", file([("Site", ARBO_TRAITS), ("Voyage [carte]", GRILLE_SIMPLE)]).encode())},
                    data={"cible": "mapline"}).json()
    assert r["rapport"][0] == "Page « Site » : une Arborescence de 3 écrans (reconnue : traits sans flèche)."
    assert r["rapport"][1].startswith("Page « Voyage » : une Carte d'expérience de 2 personas") and r["rapport"][1].endswith("(demandé par [carte] dans le nom).")


def test_aller_retour_d_un_projet_mixte():
    import json

    from conftest import FIXTURES
    from conversions.vers_drawio import mapline_to_drawio

    aller = json.loads((FIXTURES / "reservation.mapline").read_bytes())
    drawio, _, _ = mapline_to_drawio(json.dumps(aller).encode())
    retour, _, details = convert_with_pages(drawio, ".drawio", mode="flow")  # les crochets passent avant le mode
    garder = [(d["kind"], d["name"]) for d in aller["docs"] if d["kind"] in ("flow", "sitemap", "mission-map")]
    assert [(d["kind"], d["name"]) for d in retour["docs"]] == garder
    assert all(d["raison"].startswith("demandé par [") for d in details)
