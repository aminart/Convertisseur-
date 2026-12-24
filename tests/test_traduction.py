"""Version anglaise : catalogue, erreurs et comptes rendus traduits à la sortie quand l'interface demande l'anglais."""
import json
import re

import pytest

from conftest import FIXTURES
from conversions import CIBLES, DESTINATIONS, _messages_mapline, diagnostic
from conversions.sections import Titre, compte_rendu
from test_sections import _document_ppt, _document_word, _modele_ppt, _modele_word
from traduction import TEXTES, en, langue, titre

EN = {"Accept-Language": "en"}
# Mots qui trahissent du français resté dans un message anglais (hors noms cités entre “ ”)
_FRANCAIS = re.compile(r"[éèêàùçôî]|\b(le|la|les|du|des|une?|et|dans|est|pas|aucune?|fichier|modèle)\b", re.IGNORECASE)
# Textes du catalogue identiques dans les deux langues (noms propres, formats)
_IDENTIQUES = {"Markdown", "CSV", "JSON", "Documents", "Images", "SpecGen", "Mapline", "DocAnalyser", "AuditErgo",
               "1920 px", "1280 px", "800 px", ""}


def _sans_citations(texte: str) -> str:
    return re.sub(r"“[^”]*”", "“”", texte)


def _anglais(texte: str) -> None:
    assert not _FRANCAIS.search(_sans_citations(texte)), texte


def test_langue_demandee():
    class R:
        def __init__(self, valeur):
            self.headers = {"accept-language": valeur} if valeur is not None else {}

    assert langue(R("en-GB,en;q=0.9")) == "en" and langue(R("en")) == "en"
    assert langue(R("fr-FR,fr;q=0.9,en;q=0.8")) == "fr" and langue(R(None)) == "fr" and langue(R("de")) == "fr"


def test_catalogue_entierement_traduit():
    textes = set()
    for c in CIBLES:
        textes |= {c.libelle, c.famille, c.description}
        for o in c.options:
            textes |= {o.libelle, o.aide} | {ch.libelle for ch in o.choix}
    for d in DESTINATIONS:
        textes |= {d.nom, d.bouton or d.nom, d.description}
    manquants = sorted(t for t in textes if t not in TEXTES and t not in _IDENTIQUES)
    assert not manquants
    for t in textes - _IDENTIQUES:
        _anglais(TEXTES[t])


def test_catalogue_api(client):
    fr = client.get("/api/conversions").json()
    anglais = client.get("/api/conversions", headers=EN).json()
    modele_fr = next(c for c in fr["cibles"] if c["id"] == "docx-modele")
    modele_en = next(c for c in anglais["cibles"] if c["id"] == "docx-modele")
    assert modele_fr["libelle"] == "Word mis au modèle" and modele_en["libelle"] == "Word in the template"
    assert [o["id"] for o in modele_en["options"]] == [o["id"] for o in modele_fr["options"]]
    assert modele_en["options"][1]["libelle"] == "Fit into the template's sections"
    assert next(d for d in anglais["destinations"] if d["id"] == "charte")["nom"] == "the house style"


@pytest.mark.parametrize("message", [
    diagnostic(b"", ".pdf"),
    diagnostic(b"\xd0\xcf\x11\xe0abc", ".docx"),
    diagnostic(b"%PDF-1.4", ".pptx"),
    diagnostic(b"bonjour", ".xlsx"),
    diagnostic(b"bonjour", ".pdf"),
    diagnostic(b"%PDF-1.4 /Encrypt", ".pdf"),
    "Le modèle : " + "ce fichier est vide : rien à convertir.",
    "Option « Commencer à la page » : un nombre entier à partir de 1 est attendu (0).",
    "rapport.docx : un fichier .csv ne se convertit pas en Word mis au modèle. Formats acceptés : .docx, .dotx.",
    "Modèle Word : un fichier sans extension ne convient pas. Formats acceptés : .docx, .dotx.",
    "Le modèle « charte.docx » n'est pas lisible : il est peut-être abîmé ou protégé par un mot de passe.",
    "Ce document Word n'est pas lisible : il est peut-être abîmé ou protégé par un mot de passe.",
    "Document remis dans le modèle « charte.dotx » : 12 paragraphe(s), 1 tableau(x), 0 image(s). Styles, polices, marges, "
    "en-têtes et pieds de page viennent du modèle.",
    "Styles absents du modèle, remplacés par le plus proche : « Titre perso » → « Titre 1 », « Note » → « Normal »….",
    "2 graphique(s) non repris : ils ne se recopient pas d'un fichier à l'autre. Collez-les à la main.",
    "1 son ou vidéo(s) non repris : ils ne se recopient pas d'un fichier à l'autre. Collez-les à la main.",
    "3 diapositive(s) remise(s) dans le modèle « charte.potx » : masque, thème, polices et couleurs du modèle.",
    "Dispositions utilisées : « Titre et contenu » (3), « Titre seul » (1).",
    "Carte d'expérience « Réservation » : les notes des cartes, les lignes de séparation n'ont pas d'équivalent dans "
    "draw.io, non repris. Pour les garder, convertissez le projet en Markdown ou en Word.",
    "Fiche persona « Léa » : pas d'équivalent dans draw.io, non repris. Pour le garder, convertissez le projet en Markdown ou en Word.",
])
def test_messages(message):
    traduit = en(message)
    assert traduit != message
    _anglais(traduit)


def test_noms_cites_gardes():
    assert en("Dispositions utilisées : « Tableaux » (2).") == "Layouts used: “Tableaux” (2)."
    assert en("Option « Séparateur » : valeur inconnue (x).") == "Option “Separator”: unknown value (x)."
    assert titre("Début du document", "en") == "Start of the document" and titre("Diapositive 4", "en") == "Slide 4"
    assert titre("Tableaux", "en") == "Tableaux" and titre("Début du document", "fr") == "Début du document"
    assert en("Un message inconnu.") == "Un message inconnu."


def test_comptes_rendus_sections():
    sections = [Titre("Contexte", 1), Titre("Objectifs", 1), Titre("Risques", 1)]
    parties = [Titre("Début du document", 1), Titre("Contexte du projet", 1), Titre("Historique", 2)]
    rapport, avertissements = compte_rendu(sections, parties, [(None, False), (0, False), (0, True)])
    assert en(rapport[0]) == "2 parts fitted into 1 section of the template."
    assert [en(a) for a in avertissements] == ["Sections to fill in (the template's sample text kept): “Objectifs”, “Risques”.",
                                               "Parts of the document left out: “Start of the document”."]


def test_comptes_rendus_mapline():
    pages = [
        {"name": "Accueil", "dangling": 2, "skipped": ["Note", "Légende"], "flow": {"cards": 3, "links": 1}, "notes": 2,
         "type": "Flow", "raison": "demandé par [flow] dans le nom"},
        {"name": "Site", "dangling": 0, "skipped": [], "sitemap": {"screens": 5, "globals": 1}, "raison": "reconnue : traits sans flèche"},
        {"name": "Parcours", "dangling": 1, "skipped": [], "map": {"personas": 2, "steps": 4, "cards": 6, "links": 0}},
        {"name": "", "dangling": 0, "skipped": [], "empty": True, "carte": True},
        {"name": "", "dangling": 0, "skipped": [], "flow": {"cards": 1, "links": 0}, "sitemap": {"screens": 1, "globals": 0}},
    ]
    rapport, avertissements = _messages_mapline(pages)
    traduits = [en(m) for m in rapport + avertissements]
    for m in traduits:
        _anglais(m)
    assert traduits[0] == "Page “Accueil”: a Flow with 3 cards and 1 arrow (asked for by [flow] in the name)."
    assert traduits[1] == "Page “Accueil”: 2 loose texts (sticky notes, captions) kept as notes."
    assert traduits[2] == "Page “Site”: a Sitemap with 5 screens (+ 1 screen reachable from everywhere) (recognised: lines without arrows)."
    assert traduits[4] == "A Flow with 1 card and 0 arrows and a Sitemap with 1 screen."
    assert "2 arrows were attached to no shape at one end: they were not kept." in traduits[5]
    assert "Page “Accueil”: frames holding no card, left out: “Note”, “Légende”." in traduits
    assert en("1 texte libre (post-it, légende) repris en note.") == "1 loose text (sticky notes, captions) kept as a note."


def test_api_conversions_en_anglais(client):
    fichiers = {"fichier": ("rapport.docx", _document_word()), "modele": ("charte.docx", _modele_word())}
    r = client.post("/api/sections", files=fichiers, data={"cible": "docx-modele"}, headers=EN)
    assert r.json()["parties"][0]["titre"] == "Start of the document"
    r = client.post("/api/convertir", files=fichiers, data={"cible": "docx-modele", "options": json.dumps({"sections": True})}, headers=EN)
    corps = r.json()
    assert corps["rapport"][0].startswith("Document put into the template “charte.docx”")
    for m in corps["rapport"] + corps["avertissements"]:
        _anglais(m)
    fichiers = {"fichier": ("deck.pptx", _document_ppt()), "modele": ("charte.pptx", _modele_ppt())}
    r = client.post("/api/convertir", files=fichiers, data={"cible": "pptx-modele", "options": json.dumps({"sections": True})}, headers=EN)
    for m in r.json()["rapport"] + r.json()["avertissements"]:
        _anglais(m)
    projet = (FIXTURES / "reservation.mapline").read_bytes()
    r = client.post("/api/convertir", files={"fichier": ("reservation.mapline", projet)}, data={"cible": "drawio"}, headers=EN)
    dessin = r.json()
    for m in dessin["rapport"] + dessin["avertissements"]:
        _anglais(m)
    import base64
    schema = base64.b64decode(dessin["fichiers"][0]["base64"])
    r = client.post("/api/convertir", files={"fichier": ("reservation.drawio", schema)}, data={"cible": "mapline"}, headers=EN)
    for m in r.json()["rapport"] + r.json()["avertissements"]:
        _anglais(m)


def test_api_erreurs_en_anglais(client):
    r = client.post("/api/convertir", files={"fichier": ("a.csv", b"a;b")}, data={"cible": "docx-modele"}, headers=EN)
    assert r.status_code == 415 and r.json()["detail"].startswith("a.csv: a .csv file can't be converted to Word in the template.")
    r = client.post("/api/sections", files={"fichier": ("a.csv", b"a;b")}, data={"cible": "csv"}, headers=EN)
    assert r.json()["detail"] == "CSV can't be fitted into sections."
    r = client.post("/api/convertir", files={"fichier": ("vide.pdf", b"  ")}, data={"cible": "markdown"}, headers=EN)
    assert r.json()["detail"] == "This file is empty: nothing to convert."
    r = client.post("/api/convertir", files={"fichier": ("a.docx", b"pas un zip")}, data={"cible": "markdown"})
    assert r.json()["detail"].startswith("Ce n'est pas un vrai fichier Word")  # en français par défaut


# --- Interface : chaque texte a sa traduction dans frontend/src/en.json ----------------------------------------

_SRC = FIXTURES.parent.parent / "frontend" / "src"
_CHAINE = r'"((?:[^"\\]|\\.)*)"'


def _textes_interface() -> set[str]:
    textes: set[str] = set()
    for fichier in _SRC.glob("*.ts*"):
        source = fichier.read_text(encoding="utf-8")
        textes |= set(re.findall(rf"\bt\(\s*{_CHAINE}", source))
        for un, plusieurs in re.findall(rf"\btn\([^,]+,\s*{_CHAINE},\s*{_CHAINE}", source):
            textes |= {un, plusieurs}
        # Constantes traduites à l'affichage
        for nom in ("FILTRES", "GUIDE", "STATUTS", "TYPES_DOC", "PAGES", "TYPES"):
            bloc = re.search(rf"const {nom}\b[^=]*=\s*(\[.*?\]|\{{.*?\}});", source, re.DOTALL)
            if bloc:  # sans les identifiants (id, clés, premier élément des paires) ni les extensions
                valeurs = re.sub(r'id:\s*"[^"]*"|"[^"]*"\s*:|\[\s*"[a-z-]+",|extensions:\s*\[[^\]]*\]', "", bloc.group(1))
                textes |= set(re.findall(_CHAINE, valeurs)) - {"Word", "PDF", "PowerPoint", "Excel", "CSV", "JSON", "Markdown"}
    return {x.encode().decode("unicode_escape").encode("latin-1").decode("utf-8") if "\\" in x else x for x in textes}


def test_interface_entierement_traduite():
    anglais = json.loads((_SRC / "en.json").read_text(encoding="utf-8"))
    textes = _textes_interface()
    assert len(textes) > 150
    assert not sorted(textes - anglais.keys())
    assert not sorted(anglais.keys() - textes), "traductions qui ne servent plus"
    for francais, traduit in anglais.items():
        assert traduit.strip() and set(re.findall(r"\{\w+\}", francais)) == set(re.findall(r"\{\w+\}", traduit)), francais
