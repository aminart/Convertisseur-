"""draw.io → Mapline : portage des tests du script drawio-to-mapline de Mapline, et retour Mapline → draw.io."""
import base64
import json
import zlib
from urllib.parse import quote

import pytest

from conversions.drawio_fichier import NotADrawioFile
from conversions.drawio_mapline import convert, label_text
from conversions.vers_drawio import NotConvertible, extract_drawio, mapline_to_drawio


def vertex(id, value, style, x, y, w=120, h=60, parent="1"):
    return (f'<mxCell id="{id}" value="{value}" style="{style}" vertex="1" parent="{parent}">'
            f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')


def edge(id, s, t, value="", style="html=1;"):
    return (f'<mxCell id="{id}" value="{value}" style="{style}" edge="1" parent="1" source="{s}" target="{t}">'
            '<mxGeometry relative="1" as="geometry"/></mxCell>')


def model(cells):
    return f'<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(cells)}</root></mxGraphModel>'


def compress(xml):
    deflater = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = deflater.compress(quote(xml, safe="~()*!.'").encode()) + deflater.flush()
    return base64.b64encode(raw).decode()


def file(pages, compressed=False):
    return "<mxfile>" + "".join(f'<diagram name="{n}">{compress(m) if compressed else m}</diagram>' for n, m in pages) + "</mxfile>"


def run(xml, **kw):
    return convert(xml.encode(), ".drawio", **kw)


FLOWCHART = model([
    vertex("s", "Start", "ellipse;html=1;", 30, 0, 80, 40),
    vertex("a", "Ouvre&lt;br&gt;l&amp;#39;app", "rounded=1;html=1;fillColor=#dae8fc;strokeColor=#6c8ebf;", 10, 100),
    vertex("d", "OK ?", "rhombus;html=1;", 20, 200, 100, 80),
    vertex("y", "Continue", "rounded=1;html=1;", -100, 320),
    vertex("n", "Recommence", "rounded=1;html=1;", 140, 320),
    vertex("e", "", "shape=mxgraph.flowchart.terminator;html=1;", 30, 440, 80, 40),
    vertex("t", "Légende", "text;html=1;strokeColor=none;fillColor=none;", 400, 0),
    edge("1a", "s", "a"),
    edge("1b", "a", "d"),
    edge("1c", "d", "y", "Oui", "html=1;exitX=0;exitY=0.5;"),
    edge("1d", "d", "n", "", "html=1;dashed=1;strokeColor=#b85450;"),
    '<mxCell id="lbl" value="Non" style="edgeLabel;html=1;" vertex="1" parent="1d"><mxGeometry relative="1" as="geometry"/></mxCell>',
    edge("1e", "y", "e"),
    edge("1f", "n", "a"),
    edge("1g", "y", "ghost"),
])


def test_flowchart_compresse_en_flow():
    project, report = run(file([("Parcours", FLOWCHART)], compressed=True), title="Test")
    assert project["version"] == 2 and project["title"] == "Test"
    doc = project["docs"][0]
    assert doc["kind"] == "flow" and doc["name"] == "Parcours"
    flow = doc["flow"]
    by_text = {n["text"]: n for n in flow["nodes"]}
    assert sorted(n["kind"] for n in flow["nodes"]) == ["activity", "activity", "activity", "choice", "end", "start"]
    assert (by_text["Ouvre\nl'app"]["col"], by_text["Ouvre\nl'app"]["row"]) == (1, 1)
    assert (by_text["Continue"]["col"], by_text["Continue"]["row"]) == (0, 3)
    assert (by_text["Recommence"]["col"], by_text["Recommence"]["row"]) == (2, 3)
    assert by_text["Fin"]["kind"] == "end"
    assert len(flow["links"]) == 6
    oui = next(l for l in flow["links"] if l.get("label") == "Oui")
    assert oui["fromSide"] == "left"
    non = next(l for l in flow["links"] if l.get("label") == "Non")
    assert non["style"] == "dashed" and non["color"] == "#B85450"
    assert flow["styles"][f"node:{by_text[chr(10).join(['Ouvre', 'l' + chr(39) + 'app'])]['id']}"] == {"bg": "#DAE8FC", "bc": "#6C8EBF"}
    assert "1 flèche(s) sans forme" in report[0]
    assert "1 texte(s) libre(s) repris en note" in report[0]
    assert flow["brief"] == "Légende"  # loin des cartes : au-dessus du Flow
    json.dumps(project)  # sérialisable tel quel


def test_lignes_et_textes_blancs_retires_sur_carte_blanche():
    m = model([
        vertex("a", "A", "html=1;fillColor=none;strokeColor=#FFFFFF;fontColor=#ffffff;", 0, 0),
        vertex("b", "B", "html=1;fillColor=#1A1A2E;strokeColor=#FFFFFF;fontColor=#FFFFFF;", 0, 200),
        edge("x", "a", "b", "", "html=1;strokeColor=#FFFFFF;"),
    ])
    flow = run(m)[0]["docs"][0]["flow"]
    assert list(flow["styles"].values()) == [{"bg": "#1A1A2E", "bc": "#FFFFFF", "color": "#FFFFFF"}]
    assert "color" not in flow["links"][0]


def test_deux_formes_dans_une_case_ouvrent_une_colonne():
    m = model([vertex("a", "A", "html=1;", 0, 0), vertex("b", "B", "html=1;", 30, 10), vertex("c", "C", "html=1;", 200, 100),
               edge("x", "a", "c"), edge("y", "b", "c")])
    flow = run(file([("P", m)]))[0]["docs"][0]["flow"]
    assert [(n["text"], n["col"], n["row"]) for n in flow["nodes"]] == [("A", 0, 0), ("B", 1, 0), ("C", 2, 1)]


def test_userobject_modele_nu_et_svg():
    m = model(['<UserObject id="u" label="Écran &lt;b&gt;1&lt;/b&gt;"><mxCell style="html=1;" vertex="1" parent="1">'
               '<mxGeometry x="0" y="0" width="100" height="40" as="geometry"/></mxCell></UserObject>'])
    assert run(m)[0]["docs"][0]["flow"]["nodes"][0]["text"] == "Écran 1"
    contenu = file([("P", m)]).replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" content="{contenu}"><g/></svg>'
    project, _ = convert(svg.encode(), ".svg")
    assert project["docs"][0]["flow"]["nodes"][0]["text"] == "Écran 1"


def test_arborescence_sens_des_lignes_et_ecrans_globaux():
    line = "endArrow=none;html=1;"
    m = model([
        vertex("h", "Accueil", "html=1;", 200, 0),
        vertex("a", "Compte", "html=1;", 300, 100),
        vertex("b", "Catalogue", "html=1;", 100, 100),
        vertex("b1", "Produit", "html=1;", 100, 200),
        vertex("g", "Mentions légales", "html=1;", 600, 0),
        edge("1x", "h", "a", "", line),
        edge("1y", "b", "h", "", "endArrow=none;startArrow=classic;html=1;"),
        edge("1z", "b", "b1"),
        edge("1w", "a", "b1"),
    ])
    project, _ = run(file([("Site", m)]), mode="both")
    assert [d["kind"] for d in project["docs"]] == ["flow", "sitemap"]
    sitemap = project["docs"][1]["sitemap"]

    def tree(s):
        return {s["name"]: [tree(c) for c in s["children"]]} if s["children"] else s["name"]

    assert [tree(r) for r in sitemap["roots"]] == [{"Accueil": [{"Catalogue": ["Produit"]}, "Compte"]}]
    assert [s["name"] for s in sitemap["globals"]] == ["Mentions légales"]
    assert all(s["status"] == "new" for s in sitemap["globals"])


def test_etiquettes_html():
    assert label_text("<div>Un&nbsp;<b>deux</b></div><div>trois</div>", True) == "Un deux\ntrois"


def test_sans_couleurs():
    flow = run(file([("P", FLOWCHART)]), colors=False)[0]["docs"][0]["flow"]
    assert flow["styles"] == {} and all("color" not in l for l in flow["links"])


def test_page_vide_et_fichier_invalide():
    with pytest.raises(ValueError, match="rien à convertir"):
        run(file([("Vide", model([]))]))
    with pytest.raises(NotADrawioFile):
        convert(b"<html/>", ".xml")
    with pytest.raises(NotADrawioFile, match="Inclure une copie"):
        convert(b"<svg xmlns='http://www.w3.org/2000/svg'/>", ".svg")


# --- Mapline → draw.io, et retour --------------------------------------------------------------------------

def test_aller_retour_flow_et_arborescence():
    m = model([
        vertex("h", "Accueil", "html=1;", 200, 0),
        vertex("a", "Compte", "html=1;", 300, 100),
        vertex("b", "Catalogue", "html=1;", 100, 100),
        vertex("g", "Mentions légales", "html=1;", 600, 0),
        edge("1x", "h", "a"),
        edge("1y", "h", "b", "Parcourir"),
    ])
    aller, _ = run(file([("Site", m), ("Parcours", FLOWCHART)]), mode="both")
    drawio, rapport, ignores = mapline_to_drawio(json.dumps(aller).encode())
    assert len(rapport) == 4 and ignores == []
    # chaque page draw.io porte son type entre crochets : le retour refait les mêmes documents, quel que soit le mode
    retour, _ = convert(drawio, ".drawio", mode="both")
    assert [(d["kind"], d["name"]) for d in retour["docs"]] == [(d["kind"], d["name"]) for d in aller["docs"]]

    def flow_shape(f):
        texts = {n["id"]: n["text"] for n in f["nodes"]}
        return (sorted((n["text"], n["kind"]) for n in f["nodes"]),
                sorted((texts[l["from"]], texts[l["to"]], l.get("label", ""), l.get("style", "")) for l in f["links"]))

    assert flow_shape(retour["docs"][0]["flow"]) == flow_shape(aller["docs"][0]["flow"])
    sitemap_aller, sitemap_retour = aller["docs"][1]["sitemap"], retour["docs"][1]["sitemap"]

    def tree(s):
        return (s["name"], [tree(c) for c in s["children"]])

    assert [tree(r) for r in sitemap_retour["roots"]] == [tree(r) for r in sitemap_aller["roots"]]
    assert [g["name"] for g in sitemap_retour["globals"]] == ["Mentions légales"]
    # Page « Parcours » : types de cartes, flèches, étiquettes et pointillés gardés
    assert flow_shape(retour["docs"][2]["flow"]) == flow_shape(aller["docs"][2]["flow"])


def test_mapline_sans_flow_ni_arborescence(tmp_path):
    from conftest import FIXTURES

    drawio, rapport, ignores = mapline_to_drawio((FIXTURES / "reservation.mapline").read_bytes())
    assert b"<mxfile" in drawio
    assert any("Fiche persona" in r and "non repris" in r for r in ignores)
    seule_fiche = {"version": 2, "title": "", "docs": [{"id": "p", "kind": "persona", "name": "Léa", "sheet": {}}]}
    with pytest.raises(NotConvertible, match="rien à dessiner"):
        mapline_to_drawio(json.dumps(seule_fiche).encode())
    with pytest.raises(NotConvertible):
        mapline_to_drawio(b"pas du json")


def test_schema_extrait_d_un_svg():
    xml = file([("P", model([vertex("a", "A", "html=1;", 0, 0)]))])
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" content="{xml.replace("&", "&amp;").replace("<", "&lt;").replace(chr(34), "&quot;")}"/>'
    assert extract_drawio(svg.encode(), ".svg").decode() == xml


# ---------------------------------------------------------------------------- fidélité de la conversion

def flow_of(cells, **kw):
    project, report = run(file([("P", model(cells))]), **kw)
    flow = project["docs"][0]["flow"]
    return {n["text"]: n for n in flow["nodes"]}, flow, report


def test_couleurs_light_dark_gardees():
    nodes, flow, _ = flow_of([
        vertex("a", "A", "rounded=1;fillColor=light-dark(#dae8fc,#1d293b);strokeColor=light-dark(#6c8ebf,#5c79a3);", 0, 0),
        vertex("b", "B", "rounded=1;", 0, 100),
        edge("e", "a", "b", style="strokeColor=light-dark(#b85450,#ff9999);"),
    ])
    assert flow["styles"][f"node:{nodes['A']['id']}"] == {"bg": "#DAE8FC", "bc": "#6C8EBF"}
    assert flow["links"][0]["color"] == "#B85450"


def test_calques_et_formes_masques_ignores():
    nodes, flow, _ = flow_of([
        '<mxCell id="L2" parent="0" visible="0"/>',
        vertex("a", "A", "rounded=1;", 0, 0), vertex("b", "B", "rounded=1;", 0, 100),
        vertex("h", "Calque caché", "rounded=1;", 0, 200, parent="L2"),
        '<mxCell id="x" value="Forme cachée" style="rounded=1;" vertex="1" parent="1" visible="0"><mxGeometry x="200" y="0" width="120" height="60" as="geometry"/></mxCell>',
        '<mxCell id="g" value="" style="group" vertex="1" parent="1" collapsed="1"><mxGeometry x="200" y="200" width="200" height="100" as="geometry"/></mxCell>',
        vertex("gi", "Dans le groupe replié", "rounded=1;", 0, 0, parent="g"),
        edge("e", "a", "b"),
    ])
    assert sorted(nodes) == ["A", "B"]


def test_notes_et_textes_libres_repris():
    nodes, flow, report = flow_of([
        vertex("titre", "Parcours d'inscription", "text;html=1;strokeColor=none;fillColor=none;", 0, -300, 300, 30),
        vertex("a", "A", "rounded=1;", 0, 0), vertex("b", "B", "rounded=1;", 0, 100),
        vertex("n", "Penser à valider", "shape=note;whiteSpace=wrap;fillColor=#fff2cc;", 130, 0, 100, 60),
        vertex("t", "Écran à revoir", "text;html=1;strokeColor=none;fillColor=none;", 0, 165, 120, 20),
        edge("e", "a", "b"),
    ])
    assert sorted(nodes) == ["A", "B"]
    assert nodes["A"]["note"] == "Penser à valider" and nodes["B"]["note"] == "Écran à revoir"
    assert flow["brief"] == "Parcours d'inscription"
    assert "3 texte(s) libre(s) repris en note" in report[0]


def test_couloirs_et_cadres_en_etiquettes():
    nodes, _, _ = flow_of([
        vertex("p", "Client", "swimlane;horizontal=0;", 0, 0, 600, 150),
        vertex("a", "Commande", "rounded=1;", 50, 40, parent="p"),
        vertex("q", "Banque", "swimlane;horizontal=0;", 0, 150, 600, 150),
        vertex("b", "Débite", "rounded=1;", 250, 40, parent="q"),
        edge("e", "a", "b"),
    ])
    assert nodes["Commande"]["tags"] == ["Client"] and nodes["Débite"]["tags"] == ["Banque"]


def test_fleche_vers_un_groupe_et_embranchement():
    nodes, flow, report = flow_of([
        vertex("g", "", "group", 0, 0, 300, 60), vertex("a", "A", "rounded=1;", 0, 0, parent="g"),
        vertex("b", "B", "rounded=1;", 180, 0, parent="g"),
        vertex("c", "C", "rounded=1;", 180, 200), vertex("d", "D", "rounded=1;", 400, 300),
        edge("e1", "g", "c"),  # vers le groupe : depuis la forme du groupe la plus proche de C
        edge("e2", "d", "e1"),  # vers une flèche : vers là où va cette flèche
    ])
    assert "" not in nodes
    ends = {(l["from"], l["to"]) for l in flow["links"]}
    assert ends == {(nodes["B"]["id"], nodes["C"]["id"]), (nodes["D"]["id"], nodes["C"]["id"])}
    assert "sans forme" not in report[0]


def test_variables_infobulle_police_taille_gras():
    nodes, flow, _ = flow_of([
        '<UserObject label="%nom% ouvre %%" nom="Paul" placeholders="1" tooltip="Depuis le mail" id="a">'
        '<mxCell style="rounded=1;html=1;fontSize=18;fontFamily=Georgia;" vertex="1" parent="1">'
        '<mxGeometry x="0" y="0" width="120" height="60" as="geometry"/></mxCell></UserObject>',
        vertex("b", "&lt;b&gt;Valide&lt;/b&gt;", "rounded=1;html=1;fontFamily=Courier New;", 0, 100),
        vertex("c", "&lt;b&gt;Un&lt;/b&gt; mot", "rounded=1;html=1;", 0, 200),
        edge("e", "a", "b"), edge("f", "b", "c"),
    ])
    assert nodes["Paul ouvre %"]["note"] == "Depuis le mail"
    assert flow["styles"][f"node:{nodes['Paul ouvre %']['id']}"] == {"font": "lora", "size": 20}
    assert flow["styles"][f"node:{nodes['Valide']['id']}"] == {"font": "plex", "weight": 700}
    assert f"node:{nodes['Un mot']['id']}" not in flow["styles"]
    _, flow, _ = flow_of([vertex("a", "A", "rounded=1;fontSize=18;fillColor=#dae8fc;", 0, 0)], colors=False)
    assert flow["styles"] == {}


def test_arborescence_garde_les_autres_chemins_et_les_notes():
    project, _ = run(file([("Site", model([
        vertex("h", "Accueil", "rounded=0;", 200, 0), vertex("c", "Catalogue", "rounded=0;", 0, 150),
        vertex("p", "Promos", "rounded=0;", 400, 150), vertex("f", "Fiche produit", "rounded=0;", 200, 300),
        vertex("n", "Avec avis clients", "shape=note;", 330, 300, 100, 60),
        vertex("t", "Version 2", "text;strokeColor=none;fillColor=none;", 900, 600),
        edge("l1", "h", "c", style="endArrow=none;"), edge("l2", "h", "p", style="endArrow=none;"),
        edge("l3", "c", "f", style="endArrow=none;"), edge("l4", "p", "f", style="endArrow=none;"),
    ]))]), mode="sitemap")
    sitemap = project["docs"][0]["sitemap"]
    accueil = sitemap["roots"][0]
    catalogue, promos = accueil["children"]
    fiche = catalogue["children"][0]
    assert fiche["name"] == "Fiche produit" and fiche["also"] == [promos["id"]] and promos["children"] == []
    assert fiche["note"] == "Avec avis clients"
    assert sitemap["draft"] == "Version 2"


def test_cartes_en_plusieurs_morceaux_recomposees():
    """Rectangle vide + texte posé dessus + pastille « #étiquette » : une seule carte, texte et étiquettes gardés."""
    cells = [vertex("s1", "Découvre", "rounded=0;fillColor=#eeeeee;", 200, 0, 160, 40),
             vertex("s2", "Réserve", "rounded=0;fillColor=#eeeeee;", 400, 0, 160, 40),
             vertex("p", "Léa", "swimlane;horizontal=0;", 0, 60, 600, 140)]
    for i, (x, text, tag) in enumerate([(200, "Cherche un créneau", "irritant"), (400, "Paie en ligne", "mobile")]):
        cells += [vertex(f"r{i}", "", "rounded=1;fillColor=#ffffff;", x, 80, 140, 90),
                  vertex(f"t{i}", text, "text;html=1;strokeColor=none;fillColor=none;", x + 10, 85, 120, 40),
                  vertex(f"g{i}", f"#{tag}", "rounded=1;fillColor=#f8cecc;strokeColor=none;", x + 10, 140, 60, 20)]
    cells.append(edge("e", "t0", "g1"))  # accrochée aux morceaux : reliée aux cartes
    project, _ = run(file([("Carte [carte]", model(cells))]))
    blueprint = project["docs"][0]["map"]
    cards = sorted(blueprint["activities"].values(), key=lambda a: a["text"])
    assert [(c["text"], c["tags"]) for c in cards] == [("Cherche un créneau", ["irritant"]), ("Paie en ligne", ["mobile"])]
    assert [(l["from"], l["to"]) for l in blueprint["links"]] == [(cards[0]["id"], cards[1]["id"])]

    project, _ = run(file([("Flow", model(cells[3:] + [edge("e", "r0", "r1")]))]))
    nodes = project["docs"][0]["flow"]["nodes"]
    assert sorted((n["text"], n["tags"]) for n in nodes) == [("Cherche un créneau", ["irritant"]), ("Paie en ligne", ["mobile"])]


def test_une_bande_avec_de_vraies_cartes_reste_une_bande():
    nodes, _, _ = flow_of([
        vertex("band", "", "rounded=0;fillColor=#f5f5f5;", 0, 0, 600, 120),
        vertex("a", "A", "rounded=1;", 20, 20), vertex("b", "B", "rounded=1;", 300, 20),
        vertex("t", "#zone", "rounded=1;", 500, 20, 60, 20),
        edge("e", "a", "b"),
    ])
    assert {"A", "B"} <= set(nodes)
