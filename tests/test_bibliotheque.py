"""Bibliothèque de modèles de l'équipe : lue dans le dossier partagé de Studio Dock, sans jamais en sortir."""
import json
import os

import pytest

import bibliotheque


@pytest.fixture
def biblio(tmp_path, monkeypatch):
    """Un dossier partagé Studio Dock (réglages du poste) avec des modèles rangés par groupe."""
    reglages, partage = tmp_path / "reglages", tmp_path / "partage"
    reglages.mkdir()
    (reglages / "config.json").write_text(json.dumps({"shared_folder": str(partage)}), encoding="utf-8")
    racine = partage / "Modeles"
    (racine / "Direction").mkdir(parents=True)
    (racine / "Marketing" / "Salons").mkdir(parents=True)
    (racine / "Marketing" / "Salons" / "Trop profond").mkdir()
    for nom in ("Charte.dotx", "Direction/Rapport.docx", "Marketing/Présentation.potx", "Marketing/Salons/Stand.pptx",
                "Marketing/Salons/Trop profond/Caché.dotx", "~$Charte.dotx", ".cache.dotx", "notes.txt"):
        (racine / nom).write_bytes(b"PK modele " + nom.encode())
    (partage / "secret.docx").write_bytes(b"hors de la bibliotheque")
    monkeypatch.delenv("CONVERTHUB_MODELES", raising=False)
    monkeypatch.setenv("STUDIODOCK_HOME", str(reglages))
    return racine


def test_dossier_du_partage_studiodock(biblio, tmp_path, monkeypatch):
    assert bibliotheque.dossier() == (biblio, "Studio Dock")
    monkeypatch.setenv("CONVERTHUB_MODELES", str(tmp_path / "ailleurs"))
    assert bibliotheque.dossier() == (tmp_path / "ailleurs", "CONVERTHUB_MODELES")


def test_dossier_prepare_par_l_administratrice_et_variables(tmp_path, monkeypatch):
    reglages, installation = tmp_path / "reglages", tmp_path / "installation"
    reglages.mkdir()
    installation.mkdir()
    (reglages / "config.json").write_text(json.dumps({"install_folder": str(installation)}), encoding="utf-8")
    (installation / "studiodock.config.json").write_text(json.dumps({"shared_folder": "$PARTAGE_TEST/equipe"}), encoding="utf-8")
    monkeypatch.delenv("CONVERTHUB_MODELES", raising=False)
    monkeypatch.setenv("STUDIODOCK_HOME", str(reglages))
    monkeypatch.setenv("PARTAGE_TEST", str(tmp_path / "Q"))
    assert bibliotheque.dossier()[0] == tmp_path / "Q" / "equipe" / "Modeles"


def test_sans_studiodock(tmp_path, monkeypatch, client):
    monkeypatch.delenv("CONVERTHUB_MODELES", raising=False)
    monkeypatch.setenv("STUDIODOCK_HOME", str(tmp_path / "rien"))
    assert bibliotheque.dossier() == (None, "")
    assert client.get("/api/bibliotheque").json() == {"dossier": None, "source": "", "disponible": False, "modeles": []}


def test_liste_par_groupe(biblio, client):
    corps = client.get("/api/bibliotheque").json()
    assert corps["disponible"] and corps["source"] == "Studio Dock"
    assert [(m["groupe"], m["nom"], m["type"]) for m in corps["modeles"]] == [
        ("", "Charte", "word"), ("Direction", "Rapport", "word"), ("Marketing", "Présentation", "powerpoint"),
        ("Marketing/Salons", "Stand", "powerpoint")]


def test_partage_deconnecte(biblio, client):
    (biblio / "Charte.dotx").unlink()
    for p in sorted(biblio.rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    biblio.rmdir()
    corps = client.get("/api/bibliotheque").json()
    assert corps["disponible"] is False and corps["modeles"] == []


def test_telecharger_un_modele(biblio, client):
    r = client.get("/api/bibliotheque/fichier", params={"id": "Marketing/Présentation.potx"})
    assert r.status_code == 200 and r.content == b"PK modele Marketing/Pr\xc3\xa9sentation.potx"
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("identifiant", [
    "../secret.docx", "Direction/../../secret.docx", "/etc/passwd", "..\\secret.docx", "C:/Windows/win.ini",
    "notes.txt", "~$Charte.dotx", ".cache.dotx", "Marketing/Salons/Trop profond/Caché.dotx", "Absent.dotx", "",
    "Direction", "Direction/./Rapport.docx",
])
def test_rien_hors_de_la_bibliotheque(biblio, client, identifiant):
    r = client.get("/api/bibliotheque/fichier", params={"id": identifiant})
    assert r.status_code == 404 and r.json()["detail"] == "Ce modèle n'est plus dans la bibliothèque."


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="liens symboliques indisponibles")
def test_lien_vers_l_exterieur_refuse(biblio, client):
    try:
        os.symlink(biblio.parent / "secret.docx", biblio / "Lien.docx")
    except OSError:
        pytest.skip("liens symboliques non autorisés")
    assert "Lien" not in [m["nom"] for m in client.get("/api/bibliotheque").json()["modeles"]]
    assert client.get("/api/bibliotheque/fichier", params={"id": "Lien.docx"}).status_code == 404


def test_message_en_anglais(biblio, client):
    r = client.get("/api/bibliotheque/fichier", params={"id": "Absent.dotx"}, headers={"Accept-Language": "en"})
    assert r.json()["detail"] == "This template is no longer in the library."


def test_refus_depuis_un_autre_hote(biblio, client):
    r = client.get("/api/bibliotheque/fichier", params={"id": "Charte.dotx"}, headers={"Host": "evil.example"})
    assert r.status_code == 403
