"""API : catalogue, analyse, conversion, archive, et protection contre les autres sites."""
import base64
import io
import json
import zipfile

import pytest

from test_conversions import DRAWIO, _png


def test_catalogue(client):
    data = client.get("/api/conversions").json()
    ids = [c["id"] for c in data["cibles"]]
    assert ids[:3] == ["markdown", "mapline", "drawio"]
    mapline = data["cibles"][1]
    assert mapline["pour"] == ["Mapline"] and mapline["options"][0]["choix"][2] == {"valeur": "sitemap", "libelle": "une Arborescence"}
    assert ".drawio" in data["sources"]


def test_analyser(client):
    r = client.post("/api/analyser", files={"fichier": ("capture.png", _png(), "image/png")}).json()
    assert r["cibles"] == ["jpeg", "webp"]


def test_convertir_drawio_en_mapline(client):
    r = client.post("/api/convertir", files={"fichier": ("mon schéma.drawio.png", _png(drawio=True), "image/png")},
                    data={"cible": "mapline", "options": json.dumps({"mode": "both"})})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["fichiers"][0]["nom"] == "mon schéma.mapline"
    projet = json.loads(base64.b64decode(data["fichiers"][0]["base64"]))
    assert [d["kind"] for d in projet["docs"]] == ["flow", "sitemap"]
    assert data["rapport"] == ["Page « Parcours » : un Flow de 2 cartes et 1 flèche et une Arborescence de 2 écrans."]
    assert data["avertissements"] == []


def test_erreurs_lisibles(client):
    r = client.post("/api/convertir", files={"fichier": ("a.pdf", b"x")}, data={"cible": "mapline"})
    assert r.status_code == 415 and "ne se convertit pas en Projet Mapline" in r.json()["detail"]
    r = client.post("/api/convertir", files={"fichier": ("a.drawio", b"pas du xml")}, data={"cible": "mapline"})
    assert r.status_code == 422 and r.json()["detail"].startswith("Ce schéma draw.io est abîmé ou incomplet")
    assert "syntax error" in r.json()["technique"]
    r = client.post("/api/convertir", files={"fichier": ("a.drawio", DRAWIO)}, data={"cible": "mapline", "options": "[]"})
    assert r.status_code == 422
    assert client.post("/api/convertir", files={"fichier": ("a.drawio", DRAWIO)}, data={"cible": "inconnue"}).status_code == 404


def test_catalogue_des_destinations(client):
    data = client.get("/api/conversions").json()
    specgen = next(d for d in data["destinations"] if d["id"] == "specgen")
    assert specgen["preferences"] == ["markdown", "png"] and ".json" in specgen["tel_quel"]
    assert all(c in [x["id"] for x in data["cibles"]] for d in data["destinations"] for c in d["preferences"])


def test_avertissements_mapline_en_phrases(client):
    from test_drawio_mapline import FLOWCHART, file

    r = client.post("/api/convertir", files={"fichier": ("p.drawio", file([("Parcours", FLOWCHART)]).encode())}, data={"cible": "mapline"}).json()
    assert r["rapport"] == ["Page « Parcours » : un Flow de 6 cartes et 6 flèches.",
                             "Page « Parcours » : 1 texte libre (post-it, légende) repris en note."]
    assert r["avertissements"] == [
        "Page « Parcours » : 1 flèche n’était reliée à aucune forme à un bout : elle n’a pas été reprise.",
    ]


@pytest.mark.parametrize(("nom", "contenu", "debut"), [
    ("a.docx", b"pas un docx", "Ce n'est pas un vrai fichier Word (il a peut-être été renommé)"),
    ("a.docx", b"%PDF-1.7 ...", "C'est en fait un PDF renommé en .docx"),
    ("a.pptx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600, "Ce fichier PowerPoint est protégé par un mot de passe, ou enregistré dans l'ancien format"),
    ("a.pdf", b"pas un pdf", "Ce n'est pas un vrai PDF"),
    ("a.pdf", b"%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj", "Ce PDF est protégé par un mot de passe"),
    ("a.docx", b"  \n", "Ce fichier est vide"),
])
def test_fichier_inattendu_message_lisible(client, nom, contenu, debut):
    r = client.post("/api/convertir", files={"fichier": (nom, contenu)}, data={"cible": "markdown"})
    assert r.status_code == 422 and r.json()["detail"].startswith(debut), r.json()["detail"]
    assert r.json()["technique"] or debut == "Ce fichier est vide"  # le détail technique reste disponible


def test_nom_de_fichier_nettoye(client):
    r = client.post("/api/convertir", files={"fichier": ("../../x:y.csv", b"a;b\n1;2\n")}, data={"cible": "json"})
    assert r.json()["fichiers"][0]["nom"] == "x y.json"


def test_archive(client):
    fichiers = [{"nom": "a.md", "base64": base64.b64encode(b"un").decode()},
                {"nom": "../a.md", "base64": base64.b64encode(b"deux").decode()}]
    r = client.post("/api/archive", json={"fichiers": fichiers})
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        assert zf.namelist() == ["a.md", "a-2.md"] and zf.read("a-2.md") == b"deux"


# --- Sécurité : une page web ouverte dans le navigateur ne peut pas se servir de l'API -------------------

def test_hote_inconnu_refuse_dns_rebinding(client):
    assert client.get("/api/conversions", headers={"host": "piege.example.com"}).status_code == 403
    assert client.get("/health", headers={"host": "localhost:8150"}).status_code == 200


def test_modification_depuis_un_autre_site_refusee(client):
    envoi = {"files": {"fichier": ("a.csv", b"a;b\n1;2\n")}, "data": {"cible": "json"}}
    for chemin in ("/api/convertir", "/api/analyser"):
        assert client.post(chemin, headers={"origin": "https://piege.example.com"}, **envoi).status_code == 403
    assert client.post("/api/convertir", headers={"origin": "http://127.0.0.1:8020"}, **envoi).status_code == 403
    assert client.post("/api/convertir", headers={"sec-fetch-site": "cross-site"}, **envoi).status_code == 403
    assert client.post("/api/archive", json={"fichiers": []}, headers={"origin": "https://piege.example.com"}).status_code == 403
    assert client.post("/api/convertir", headers={"origin": "http://127.0.0.1"}, **envoi).status_code == 200
    assert client.post("/api/convertir", **envoi).status_code == 200


def test_entetes_de_protection(client):
    r = client.get("/health")
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cross-origin-resource-policy"] == "same-origin"
