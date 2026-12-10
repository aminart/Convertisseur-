"""Ranger les parties d'un document dans les sections d'un modèle : association par le titre, sans IA.

Les titres sont comparés une fois normalisés : sans numéro (« 2. », « 1.1 », « III) »), sans accents ni majuscules,
sans mots vides, au singulier. « 2. Objectifs du projet » rejoint ainsi la section « Objectifs ». Chaque partie
reçoit une destination (le « plan ») :
- le numéro d'une section du modèle : la partie y va, sous le titre du modèle (son propre titre est retiré) ;
- SUITE : la partie suit celle d'au-dessus, avec son titre (une sous-partie, une diapositive qui suit) ;
- None : la partie est laissée de côté.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

SUITE = "suite"

_MOTS_VIDES = {"le", "la", "les", "l", "de", "du", "des", "d", "et", "ou", "a", "au", "aux", "en", "pour", "par",
               "un", "une", "sur", "dans", "avec", "the", "of", "and", "for", "to", "in"}
_NUMERO = re.compile(r"^\s*(?:(?:\d+(?:\.\d+)*\.?|[ivxlcdm]+[.)]|[a-z][.)])\s*)+", re.IGNORECASE)
_SEUIL = 0.5


@dataclass
class Titre:
    titre: str
    niveau: int  # 1 = titre principal


def _mots(titre: str) -> frozenset[str]:
    texte = unicodedata.normalize("NFKD", titre)
    texte = "".join(c for c in texte if not unicodedata.combining(c)).lower()
    texte = _NUMERO.sub("", texte)
    mots = set()
    for mot in re.findall(r"[a-z0-9]+", texte):
        if mot in _MOTS_VIDES:
            continue
        if len(mot) > 3 and mot[-1] in "sx":
            mot = mot[:-1]  # objectifs → objectif, travaux → travau (des deux côtés : ça suffit)
        mots.add(mot)
    return frozenset(mots)


def ressemblance(a: str, b: str) -> float:
    """1 : mêmes mots. Une moitié de mots en commun, ou les mots de l'un tous dans l'autre : au moins 0,5."""
    ma, mb = _mots(a), _mots(b)
    if not ma or not mb:
        return 0.0
    commun = len(ma & mb)
    score = commun / len(ma | mb)
    if commun and (ma <= mb or mb <= ma):
        score = max(score, 0.6)
    return score


def associer(parties: list[Titre], sections: list[Titre], suite_sans_niveau: bool = False) -> list:
    """Le plan proposé : chaque partie va dans la section au titre le plus ressemblant.

    Une partie sans section suit celle d'au-dessus si elle en est une sous-partie (titre de niveau plus bas), ou si
    suite_sans_niveau (diapositives : celles qui suivent un titre de section l'accompagnent). Sinon, elle est ignorée."""
    plan: list = []
    porteur: int | None = None  # niveau de la dernière partie rangée
    for partie in parties:
        scores = [ressemblance(partie.titre, s.titre) for s in sections]
        meilleur = max(range(len(scores)), key=lambda i: (scores[i], -i), default=None)
        if meilleur is not None and scores[meilleur] >= _SEUIL:
            plan.append(meilleur)
            porteur = partie.niveau
        elif porteur is not None and (suite_sans_niveau or partie.niveau > porteur):
            plan.append(SUITE)
        else:
            plan.append(None)
            porteur = None
    return plan


def valider(plan, parties: int, sections: int) -> list:
    """Le plan reçu de l'interface, vérifié : une destination par partie."""
    if not isinstance(plan, list) or len(plan) != parties:
        raise ValueError("Le rangement dans les sections ne correspond plus au fichier : vérifiez-le de nouveau.")
    propre = []
    for d in plan:
        if d is None or d == SUITE or (isinstance(d, int) and not isinstance(d, bool) and 0 <= d < sections):
            propre.append(d)
        else:
            raise ValueError("Le rangement dans les sections ne correspond plus au modèle : vérifiez-le de nouveau.")
    return propre


def resoudre(plan: list) -> list[tuple[int | None, bool]]:
    """Pour chaque partie : (section où elle va, son titre est-il gardé). SUITE prend la section de la partie d'avant."""
    effectif: list[tuple[int | None, bool]] = []
    for d in plan:
        if d == SUITE:
            effectif.append((effectif[-1][0] if effectif else None, True))
        else:
            effectif.append((d, False))
    return effectif


def compte_rendu(sections: list[Titre], parties: list[Titre], effectif: list[tuple[int | None, bool]]) -> tuple[list[str], list[str]]:
    remplies = {s for s, _ in effectif if s is not None}
    rangees = sum(1 for s, _ in effectif if s is not None)
    rapport = [f"{rangees} partie(s) rangée(s) dans {len(remplies)} section(s) du modèle."]
    avertissements = []
    vides = [s.titre for i, s in enumerate(sections) if i not in remplies]
    if vides:
        liste = ", ".join(f"« {t} »" for t in vides[:8])
        avertissements.append(f"Section(s) à compléter (texte d'exemple du modèle gardé) : {liste}{'…' if len(vides) > 8 else ''}.")
    ignorees = [p.titre for p, (s, _) in zip(parties, effectif) if s is None]
    if ignorees:
        liste = ", ".join(f"« {t} »" for t in ignorees[:8])
        avertissements.append(f"Partie(s) du document laissée(s) de côté : {liste}{'…' if len(ignorees) > 8 else ''}.")
    return rapport, avertissements
