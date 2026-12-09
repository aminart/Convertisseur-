"""Serveur de l'app : l'API sous /api, /health pour Studio Dock, et l'interface compilée pour tout le reste."""
from __future__ import annotations

import base64
import io
import json
import logging
import mimetypes
import re
import zipfile
from pathlib import PurePath

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

import bibliotheque
import securite
from traduction import langue, titre, traduire
from app_info import APP_ID, APP_NAME, VERSION, dossier_interface
from conversions import (CIBLES, DESTINATIONS, PAR_ID, TOUTES_LES_SOURCES, ConversionError, apercu_office, archive_suspecte,
                         cibles_pour, diagnostic, verifier_modele)

TAILLE_MAX = 200 * 1024 * 1024  # 200 Mo par fichier
APERCU_MAX = 300_000  # caractères d'aperçu renvoyés à l'interface

journal = logging.getLogger("converthub")

app = FastAPI(title=APP_NAME, version=VERSION)
securite.proteger(app, APP_NAME)

mimetypes.add_type("text/markdown", ".md")
mimetypes.add_type("application/json", ".mapline")
mimetypes.add_type("application/xml", ".drawio")
mimetypes.add_type("image/webp", ".webp")


class ErreurConversion(Exception):
    """Un fichier qui ne se convertit pas : un message pour la personne, et le détail technique à part (repliable)."""

    def __init__(self, message: str, technique: str | None = None) -> None:
        super().__init__(message)
        self.message, self.technique = message, technique


@app.exception_handler(ErreurConversion)
def _erreur_conversion(requete: Request, exc: ErreurConversion) -> JSONResponse:
    return JSONResponse({"detail": traduire(exc.message, langue(requete)), "technique": exc.technique}, status_code=422)


@app.exception_handler(HTTPException)
def _erreur_http(requete: Request, exc: HTTPException) -> JSONResponse:
    detail = traduire(exc.detail, langue(requete)) if isinstance(exc.detail, str) else exc.detail
    return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=exc.headers)


@app.get("/health")
def sante() -> dict[str, str]:
    """Contrat de Studio Dock : répond dès que le serveur tourne, avec l'identifiant de l'app."""
    return {"status": "ok", "app": APP_ID, "name": APP_NAME, "version": VERSION}


# --- Catalogue ----------------------------------------------------------------------------------------------

@app.get("/api/conversions")
def conversions(requete: Request) -> dict[str, object]:
    """Les formats d'arrivée, leurs formats de départ et leurs options, dans la langue demandée."""
    lang = langue(requete)

    def t(texte: str) -> str:
        return traduire(texte, lang)

    return {
        "sources": sorted(TOUTES_LES_SOURCES),
        "taille_max": TAILLE_MAX,
        "cibles": [
            {
                "id": c.id, "libelle": t(c.libelle), "extension": c.extension, "famille": t(c.famille),
                "description": t(c.description), "pour": list(c.pour), "sources": sorted(c.sources),
                "options": [
                    {"id": o.id, "libelle": t(o.libelle), "type": o.type, "defaut": o.defaut, "aide": t(o.aide),
                     "choix": [{"valeur": ch.valeur, "libelle": t(ch.libelle)} for ch in o.choix], "accepte": list(o.accepte),
                     "masque_si": o.masque_si or None}
                    for o in c.options
                ],
            }
            for c in CIBLES
        ],
        "destinations": [
            {"id": d.id, "nom": t(d.nom), "bouton": t(d.bouton or d.nom), "description": t(d.description),
             "preferences": list(d.preferences), "tel_quel": sorted(d.tel_quel)}
            for d in DESTINATIONS
        ],
    }


def _extension(nom: str) -> str:
    return PurePath(nom).suffix.lower()


def _radical(nom: str) -> str:
    """« schema.drawio.png » → « schema » ; caractères interdits dans un nom de fichier retirés."""
    radical = PurePath(PurePath(nom).name).stem
    radical = re.sub(r"\.(drawio|dio)$", "", radical, flags=re.IGNORECASE)
    radical = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", radical).strip(" .")
    return radical[:120] or "document"


async def _lire(fichier: UploadFile) -> bytes:
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(status_code=413, detail=f"{fichier.filename} dépasse {TAILLE_MAX // (1024 * 1024)} Mo.")
    return contenu


@app.post("/api/analyser")
async def analyser(fichier: UploadFile = File(...)) -> dict[str, object]:
    """Les conversions possibles pour ce fichier (une image sans schéma draw.io n'a que les formats d'image)."""
    nom = fichier.filename or "document"
    extension = _extension(nom)
    contenu = await _lire(fichier)
    cibles = await run_in_threadpool(cibles_pour, extension, contenu)
    return {"nom": nom, "extension": extension, "cibles": [c.id for c in cibles]}


def _cible(nom: str, extension: str, cible: str):
    choisie = PAR_ID.get(cible)
    if choisie is None:
        raise HTTPException(status_code=404, detail=f"Conversion inconnue : {cible}.")
    if extension not in choisie.sources:
        acceptes = ", ".join(sorted(choisie.sources))
        raise HTTPException(status_code=415, detail=f"{nom} : un fichier {extension or 'sans extension'} ne se convertit pas en {choisie.libelle}. Formats acceptés : {acceptes}.")
    return choisie


async def _modele(choisie, modele: UploadFile | None, lues: dict) -> None:
    """Le second fichier (modèle), vérifié et rangé dans les options lues."""
    option_fichier = next((o for o in choisie.options if o.type == "fichier"), None)
    if option_fichier is not None and modele is not None and modele.filename:
        nom_modele = PurePath(modele.filename).name
        if _extension(nom_modele) not in option_fichier.accepte:
            raise HTTPException(status_code=415, detail=f"{option_fichier.libelle} : un fichier {_extension(nom_modele) or 'sans extension'} "
                                                        f"ne convient pas. Formats acceptés : {', '.join(option_fichier.accepte)}.")
        lues[option_fichier.id] = (nom_modele, await _lire(modele))


@app.post("/api/sections")
async def sections(requete: Request, fichier: UploadFile = File(...), cible: str = Form(...), modele: UploadFile | None = File(None)) -> dict[str, object]:
    """Mise au modèle rangée par sections : les sections du modèle, les parties du document et le plan proposé."""
    nom = fichier.filename or "document"
    extension = _extension(nom)
    choisie = _cible(nom, extension, cible)
    if choisie.sections is None:
        raise HTTPException(status_code=404, detail=f"{choisie.libelle} ne se range pas par sections.")
    lues: dict[str, object] = {}
    await _modele(choisie, modele, lues)
    contenu = await _lire(fichier)
    try:
        nom_modele, donnees = verifier_modele(contenu, extension, lues)
        sections_modele, parties, plan = await run_in_threadpool(choisie.sections, contenu, donnees, nom_modele)
    except ConversionError as exc:
        raise ErreurConversion(str(exc)) from exc
    except Exception as exc:
        journal.exception("Sections %s impossibles", extension)
        raise ErreurConversion(diagnostic(contenu, extension) or "Ce fichier n'a pas pu être lu : il est peut-être abîmé.",
                               f"{type(exc).__name__} : {exc}") from exc
    lang = langue(requete)
    return {"sections": [{"titre": titre(t.titre, lang), "niveau": t.niveau} for t in sections_modele],
            "parties": [{"titre": titre(t.titre, lang), "niveau": t.niveau} for t in parties], "plan": plan}


@app.post("/api/convertir")
async def convertir(requete: Request, fichier: UploadFile = File(...), cible: str = Form(...), options: str = Form("{}"),
                    modele: UploadFile | None = File(None), plan: str | None = Form(None)) -> dict[str, object]:
    nom = fichier.filename or "document"
    extension = _extension(nom)
    choisie = _cible(nom, extension, cible)
    try:
        brutes = json.loads(options or "{}")
        if not isinstance(brutes, dict):
            raise ValueError
        lues = choisie.lire_options(brutes)
        if plan and lues.get("sections"):  # le rangement vérifié pour ce fichier
            lues["plan"] = json.loads(plan)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc) or "Options illisibles.") from exc
    await _modele(choisie, modele, lues)

    contenu = await _lire(fichier)
    if not contenu.strip():
        raise ErreurConversion(diagnostic(contenu, extension) or "Ce fichier est vide.")
    piege = archive_suspecte(contenu, extension)  # avant toute lecture : la décompression saturerait la mémoire
    if piege:
        raise ErreurConversion(piege)
    try:
        # À part : pendant une longue conversion, le serveur continue de répondre (autres fichiers, /health)
        resultat = await run_in_threadpool(choisie.convertir, contenu, extension, _radical(nom), lues)
    except ConversionError as exc:
        raise ErreurConversion(str(exc), getattr(exc, "technique", None)) from exc
    except Exception as exc:  # fichier abîmé ou inattendu : message lisible, détail dans le journal (sans le contenu)
        journal.exception("Conversion %s → %s impossible", extension, cible)
        message = diagnostic(contenu, extension) or ("Ce fichier n'a pas pu être lu : il est peut-être abîmé. Ouvrez-le "
                                                     "dans son logiciel et enregistrez-le de nouveau, puis réessayez.")
        raise ErreurConversion(message, f"{type(exc).__name__} : {exc}") from exc

    apercu = resultat.apercu
    return {
        "fichiers": [
            {"nom": n, "type": mimetypes.guess_type(n)[0] or "application/octet-stream", "taille": len(d),
             "base64": base64.b64encode(d).decode("ascii")}
            for n, d in resultat.fichiers
        ],
        "rapport": [traduire(r, langue(requete)) for r in resultat.rapport],
        "avertissements": [traduire(a, langue(requete)) for a in resultat.avertissements],
        "apercu": apercu[:APERCU_MAX] if apercu else None,
        "apercu_tronque": bool(apercu and len(apercu) > APERCU_MAX),
    }


@app.get("/api/bibliotheque")
async def bibliotheque_de_modeles() -> dict[str, object]:
    """Les modèles de l'équipe (dossier partagé de Studio Dock, ou CONVERTHUB_MODELES), en lecture seule."""
    racine, source = bibliotheque.dossier()
    if racine is None:
        return {"dossier": None, "source": "", "disponible": False, "modeles": []}
    disponible = await run_in_threadpool(racine.is_dir)  # un lecteur réseau déconnecté peut être lent à répondre
    modeles = await run_in_threadpool(bibliotheque.lister, racine) if disponible else []
    return {"dossier": str(racine), "source": source, "disponible": disponible, "modeles": [m.public() for m in modeles]}


@app.get("/api/bibliotheque/fichier")
async def modele_de_la_bibliotheque(id: str) -> FileResponse:
    racine, _ = bibliotheque.dossier()
    chemin = await run_in_threadpool(bibliotheque.chemin_sur, racine, id) if racine is not None else None
    if chemin is None:
        raise HTTPException(status_code=404, detail="Ce modèle n'est plus dans la bibliothèque.")
    if chemin.stat().st_size > TAILLE_MAX:
        raise HTTPException(status_code=413, detail=f"{chemin.name} dépasse {TAILLE_MAX // (1024 * 1024)} Mo.")
    return FileResponse(chemin, filename=chemin.name, media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store"})


@app.post("/api/apercu")
async def apercu(fichier: UploadFile = File(...)) -> dict[str, object]:
    """Le texte d'un Word ou d'un PowerPoint produit, pour l'aperçu : calculé seulement quand on le demande."""
    extension = _extension(fichier.filename or "")
    contenu = await _lire(fichier)
    piege = archive_suspecte(contenu, extension)
    if piege:
        raise ErreurConversion(piege)
    try:
        texte = await run_in_threadpool(apercu_office, contenu, extension)
    except Exception as exc:
        raise ErreurConversion("Aperçu indisponible pour ce fichier.", f"{type(exc).__name__} : {exc}") from exc
    return {"apercu": texte[:APERCU_MAX], "apercu_tronque": len(texte) > APERCU_MAX}


class FichierArchive(BaseModel):
    nom: str
    base64: str


class DemandeArchive(BaseModel):
    fichiers: list[FichierArchive] = Field(min_length=1)


@app.post("/api/archive")
def archive(demande: DemandeArchive) -> Response:
    """Tous les fichiers convertis dans un seul .zip ; deux fichiers du même nom sont numérotés."""
    tampon = io.BytesIO()
    utilises: set[str] = set()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in demande.fichiers:
            base = PurePath(PurePath(f.nom.replace("\\", "/")).name)
            nom, n = str(base) or "fichier", 1
            while nom.lower() in utilises:
                n += 1
                nom = f"{base.stem}-{n}{base.suffix}"
            utilises.add(nom.lower())
            try:
                zf.writestr(nom, base64.b64decode(f.base64, validate=True))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=f"{f.nom} : contenu illisible.") from exc
    return Response(tampon.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="conversions.zip"'})


# --- Interface compilée -------------------------------------------------------------------------------------

_INTERFACE = dossier_interface()
if (_INTERFACE / "index.html").is_file():
    if (_INTERFACE / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=_INTERFACE / "assets"), name="assets")

    @app.get("/{chemin:path}", include_in_schema=False)
    def interface(chemin: str) -> FileResponse:
        fichier = (_INTERFACE / chemin).resolve()
        if chemin and fichier.is_file() and _INTERFACE.resolve() in fichier.parents:
            return FileResponse(fichier)
        return FileResponse(_INTERFACE / "index.html")
