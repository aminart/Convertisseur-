"""
Bibliothèque de modèles de l'équipe : des .dotx/.docx et .potx/.pptx rangés dans un dossier partagé, en lecture seule.

Où est le dossier (le premier trouvé) :
1. la variable d'environnement CONVERTHUB_MODELES (un chemin) ;
2. le dossier « Modeles » du dossier partagé de Studio Dock. Studio Dock le retient dans ses réglages du poste
   (%LOCALAPPDATA%\\StudioDock\\config.json, clé « shared_folder ») ou dans ceux préparés par l'administratrice
   (studiodock.config.json du dossier d'installation). Le chemin peut contenir des variables (%USERNAME%…).

Les sous-dossiers servent de groupes (« Direction », « Marketing »…), sur deux niveaux au plus. Rien n'est jamais
écrit dans ce dossier, et aucun fichier n'en est lu hors de lui (chemins vérifiés après résolution des liens).
"""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SOUS_DOSSIER = "Modeles"
TYPES = {".dotx": "word", ".docx": "word", ".potx": "powerpoint", ".pptx": "powerpoint"}
PROFONDEUR = 3  # éléments de chemin au plus : deux niveaux de sous-dossiers, puis le fichier
MAX_FICHIERS = 500


def _lire_json(chemin: Path) -> dict[str, Any]:
    try:
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
        return donnees if isinstance(donnees, dict) else {}
    except (OSError, ValueError):
        return {}


def _developper(brut: Any) -> Path | None:
    brut = str(brut or "").strip()
    return Path(os.path.expanduser(os.path.expandvars(brut))) if brut else None


def reglages_studiodock() -> Path | None:
    """Dossier des réglages de Studio Dock sur ce poste (le même calcul que Studio Dock)."""
    if autre := os.environ.get("STUDIODOCK_HOME", "").strip():
        return Path(autre).expanduser()
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "StudioDock"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "StudioDock"
    return None


def partage_studiodock() -> Path | None:
    """Le dossier partagé de l'équipe, tel que Studio Dock le connaît (réglages du poste, sinon préparés)."""
    dossier = reglages_studiodock()
    if dossier is None:
        return None
    locaux = _lire_json(dossier / "config.json")
    prepares: dict[str, Any] = {}
    for base in dict.fromkeys(p for p in (_developper(locaux.get("install_folder")), dossier) if p is not None):
        prepares.update(_lire_json(base / "studiodock.config.json"))
    return _developper({**prepares, **locaux}.get("shared_folder"))


def dossier() -> tuple[Path | None, str]:
    """(dossier de la bibliothèque, d'où vient ce choix) ; le dossier peut ne pas exister (partage déconnecté)."""
    if direct := _developper(os.environ.get("CONVERTHUB_MODELES")):
        return direct, "CONVERTHUB_MODELES"
    partage = partage_studiodock()
    if partage is not None:
        accentue = partage / "Modèles"
        return (accentue if not (partage / SOUS_DOSSIER).is_dir() and accentue.is_dir() else partage / SOUS_DOSSIER), "Studio Dock"
    return None, ""


@dataclass
class Modele:
    id: str  # chemin relatif, avec des « / »
    nom: str
    groupe: str
    type: str
    taille: int
    modifie: float

    def public(self) -> dict[str, Any]:
        return {"id": self.id, "nom": self.nom, "groupe": self.groupe, "type": self.type, "taille": self.taille,
                "modifie": self.modifie}


def lister(racine: Path) -> list[Modele]:
    """Les modèles du dossier, triés par groupe puis par nom. Fichiers cachés et verrous d'Office (~$) ignorés."""
    trouves: list[Modele] = []
    base = racine.resolve()

    def parcourir(courant: Path, profondeur: int) -> None:
        try:
            entrees = sorted(courant.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            return
        for p in entrees:
            if len(trouves) >= MAX_FICHIERS:
                return
            if p.name.startswith((".", "~$")):
                continue
            try:
                if p.is_dir():
                    if profondeur < PROFONDEUR:
                        parcourir(p, profondeur + 1)
                    continue
                if p.suffix.lower() not in TYPES or not p.is_file() or not p.resolve().is_relative_to(base):
                    continue
                infos = p.stat()
            except OSError:
                continue
            relatif = p.relative_to(racine)
            trouves.append(Modele(relatif.as_posix(), p.stem, relatif.parent.as_posix() if relatif.parent.parts else "",
                                  TYPES[p.suffix.lower()], infos.st_size, infos.st_mtime))

    parcourir(racine, 1)
    return sorted(trouves, key=lambda m: (m.groupe.lower(), m.nom.lower()))


def chemin_sur(racine: Path, identifiant: str) -> Path | None:
    """Le fichier d'un modèle, seulement s'il est bien dans la bibliothèque et que c'est un modèle ; None sinon."""
    if not identifiant or "\\" in identifiant or identifiant.startswith("/") or "\x00" in identifiant:
        return None
    parties = identifiant.split("/")
    if len(parties) > PROFONDEUR or any(p in ("", ".", "..") or p.startswith((".", "~$")) or ":" in p for p in parties):
        return None
    try:
        base = racine.resolve()
        chemin = (racine / identifiant).resolve()
    except (OSError, RuntimeError):
        return None
    if not chemin.is_relative_to(base) or chemin.suffix.lower() not in TYPES or not chemin.is_file():
        return None
    return chemin
