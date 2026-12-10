"""Sécurité : pages web piégées (toutes les routes qui modifient) et fichiers piégés (bombes de décompression, XML)."""
import base64
import io
import json
import zipfile
import zlib

import pytest
from docx import Document

import conversions
from conversions.drawio_fichier import NotADrawioFile, graph_models
from conversions.modele_word import _XML_SUR
from test_sections import _document_word, _modele_word

PIEGE = {"origin": "https://piege.example.com"}


def _envois():
    fichiers = {"fichier": ("rapport.docx", _document_word()), "modele": ("charte.docx", _modele_word())}
    return {
        "/api/analyser": {"files": {"fichier": ("a.csv", b"a;b\n1;2\n")}},
        "/api/convertir": {"files": {"fichier": ("a.csv", b"a;b\n1;2\n")}, "data": {"cible": "json"}},
        "/api/sections": {"files": fichiers, "data": {"cible": "docx-modele"}},
        "/api/archive": {"json": {"fichiers": [{"nom": "a.txt", "base64": "YQ=="}]}},
        "/api/apercu": {"files": {"fichier": ("rapport.docx", _document_word())}},
    }


@pytest.mark.parametrize("chemin", ["/api/analyser", "/api/convertir", "/api/sections", "/api/archive", "/api/apercu"])
def test_toutes_les_routes_refusent_un_autre_site(client, chemin):
    envoi = _envois()[chemin]
    assert client.post(chemin, headers=PIEGE, **envoi).status_code == 403
    assert client.post(chemin, headers={"origin": "http://127.0.0.1:8020"}, **envoi).status_code == 403  # autre app locale
    assert client.post(chemin, headers={"sec-fetch-site": "same-site"}, **envoi).status_code == 403
    assert client.post(chemin, headers={"origin": "http://127.0.0.1"}, **envoi).status_code == 200  # l'interface
    assert client.post(chemin, headers={"host": "localhost:8150", "origin": "http://localhost:8150"}, **envoi).status_code == 200


def test_routes_post_toutes_couvertes():
    from main import app

    postees = {r.path for r in app.routes if "POST" in getattr(r, "methods", set())}
    assert postees == set(_envois())


# --- Bombes de décompression ----------------------------------------------------------------------------------

def _docx_gonfle(mo: int) -> bytes:
    """Un vrai .docx, plus une image de `mo` Mo de zéros : quelques Ko compressé."""
    b = io.BytesIO()
    Document().save(b)
    source = zipfile.ZipFile(io.BytesIO(b.getvalue()))
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for nom in source.namelist():
            z.writestr(nom, source.read(nom))
        z.writestr("word/media/gonfle.bin", b"\0" * (mo * 1024 * 1024))
    return sortie.getvalue()


@pytest.fixture
def plafond_bas(monkeypatch):
    monkeypatch.setattr(conversions, "DECOMPRESSE_MAX", 2 * 1024 * 1024)  # 2 Mo, pour des tests rapides


def test_bombe_office_refusee_avant_lecture(client, plafond_bas):
    gonfle = _docx_gonfle(3)
    assert len(gonfle) < 100_000
    for cible in ("markdown", "docx-modele"):
        r = client.post("/api/convertir", files={"fichier": ("bombe.docx", gonfle), "modele": ("charte.docx", _modele_word())},
                        data={"cible": cible})
        assert r.status_code == 422 and "énorme une fois ouvert" in r.json()["detail"], r.text
    # piégé dans le modèle, ou au rangement par sections
    r = client.post("/api/convertir", files={"fichier": ("rapport.docx", _document_word()), "modele": ("bombe.docx", gonfle)},
                    data={"cible": "docx-modele"})
    assert r.status_code == 422 and r.json()["detail"].startswith("Le modèle : ce fichier deviendrait énorme")
    r = client.post("/api/sections", files={"fichier": ("bombe.docx", gonfle), "modele": ("charte.docx", _modele_word())},
                    data={"cible": "docx-modele"}, headers={"Accept-Language": "en"})
    assert r.status_code == 422 and r.json()["detail"].startswith("This file would become huge once opened")
    # sous le plafond, pas de refus pour cette raison
    assert "énorme" not in client.post("/api/convertir", files={"fichier": ("a.docx", _docx_gonfle(1))}, data={"cible": "markdown"}).text


def test_bombe_drawio_refusee():
    page = base64.b64encode(zlib.compress(b"<mxGraphModel>" + b" " * (60 * 1024 * 1024) + b"</mxGraphModel>")[2:-4]).decode()
    assert len(page) < 200_000
    with pytest.raises(NotADrawioFile, match="démesurée"):
        graph_models(f'<mxfile><diagram name="P">{page}</diagram></mxfile>')
    petite = base64.b64encode(zlib.compress(b'<mxGraphModel><root><mxCell id="0"/></root></mxGraphModel>')[2:-4]).decode()
    assert graph_models(f'<mxfile><diagram name="P">{petite}</diagram></mxfile>')[0][0] == "P"


# --- XML piégé ------------------------------------------------------------------------------------------------

def test_xml_sans_entites_ni_fichiers_locaux():
    from lxml import etree

    xxe = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/hostname">]><r>&x;</r>'
    racine = etree.fromstring(xxe, _XML_SUR)
    secret = open("/etc/hostname").read().strip() if __import__("os").path.exists("/etc/hostname") else "localhost"
    assert not (racine.text or "").strip() and secret not in etree.tostring(racine).decode()  # le fichier local n'est pas lu
    rire = (b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
            b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]><r>&c;</r>')
    assert len(etree.tostring(etree.fromstring(rire, _XML_SUR))) < 100  # entités non développées


def test_plan_piege_refuse(client):
    fichiers = {"fichier": ("rapport.docx", _document_word()), "modele": ("charte.docx", _modele_word())}
    for plan in ('[0, 0, 0, 0, 999]', '[true, null, null, null, null]', '{"a": 1}', '["../x", 0, 0, 0, 0]', '[[0], 0, 0, 0, 0]'):
        r = client.post("/api/convertir", files=fichiers, data={"cible": "docx-modele", "options": json.dumps({"sections": True}), "plan": plan})
        assert r.status_code == 422, plan


def test_apercu_sur_demande(client, plafond_bas):
    r = client.post("/api/apercu", files={"fichier": ("rapport.docx", _document_word())})
    assert r.status_code == 200 and "Contexte" in r.json()["apercu"]
    assert client.post("/api/apercu", files={"fichier": ("a.csv", b"a;b")}).status_code == 422
    r = client.post("/api/apercu", files={"fichier": ("bombe.docx", _docx_gonfle(3))})
    assert r.status_code == 422 and "énorme" in r.json()["detail"]


def test_apercu_powerpoint_sans_reperes(client):
    from pptx import Presentation

    p = Presentation()
    p.slides.add_slide(p.slide_layouts[1]).shapes.title.text = "Titre"
    b = io.BytesIO()
    p.save(b)
    r = client.post("/api/apercu", files={"fichier": ("p.pptx", b.getvalue())})
    assert r.status_code == 200 and "Titre" in r.json()["apercu"] and "<!--" not in r.json()["apercu"]
