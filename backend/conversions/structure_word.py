"""
Structure d'un document Word écrit sans styles : faux titres et listes tapées à la main.

Règles (déterministes) :
- Titres, seulement si le document n'a aucun vrai titre : ligne courte (100 caractères, 14 mots au plus, sans point
  final), en gras ou plus grande que le texte courant. Le niveau vient de la numérotation (« 1. », « 1.2 »), sinon
  de la taille (la plus grande = niveau 1). Si plus d'un paragraphe sur deux passerait pour un titre (document tout en
  gras), rien n'est deviné.
- Listes : « - », « • », « – », « * »… en début de ligne → puce ; « 1. », « 2) », « a) »… → liste numérotée, quand au
  moins deux lignes de suite sont numérotées. Les vraies listes Word ne sont pas touchées.
"""
from __future__ import annotations

import re
from collections import Counter

from docx.oxml.ns import qn
from lxml import etree

_PUCE = re.compile(r"^\s*[-•–—*·▪◦‣►➢✓]\s+")
_NUMERO = re.compile(r"^\s*(?:\d{1,2}|[a-zA-Z])[.)]\s+")
_NUMERO_TITRE = re.compile(r"^\s*(\d{1,2}(?:\.\d{1,2}){0,5})\.?\s+\S")
_FIN_DE_PHRASE = (".", ",", ";", ":", "!")


def _val(el, tag: str) -> str | None:
    enfant = el.find(qn(tag)) if el is not None else None
    return enfant.get(qn("w:val")) if enfant is not None else None


def _texte(el) -> str:
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def _actif(el) -> bool:
    return el is not None and (el.get(qn("w:val")) or "1").lower() not in ("0", "false", "off")


class _Proprietes:
    """Taille et gras effectifs d'un morceau de texte : le sien, sinon celui du style du paragraphe, sinon le défaut."""

    def __init__(self, styles_racine) -> None:
        self.styles = {s.get(qn("w:styleId")): s for s in styles_racine.findall(qn("w:style"))}
        self.normal = next((i for i, s in self.styles.items()
                            if s.get(qn("w:type")) == "paragraph" and s.get(qn("w:default")) in ("1", "true", "on")), None)
        rpr = styles_racine.find(f"{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}")
        self.taille_defaut = int(_val(rpr, "w:sz") or 20) if rpr is not None else 20
        self.gras_defaut = rpr is not None and _actif(rpr.find(qn("w:b")))

    def _du_style(self, style_id: str | None, tag: str):
        vus = set()
        while style_id and style_id not in vus:
            vus.add(style_id)
            style = self.styles.get(style_id)
            if style is None:
                return None
            rpr = style.find(qn("w:rPr"))
            if rpr is not None and rpr.find(qn(tag)) is not None:
                return rpr.find(qn(tag))
            style_id = _val(style, "w:basedOn")
        return None

    def de(self, run, style_id: str | None) -> tuple[int, bool]:
        rpr = run.find(qn("w:rPr"))
        sz = rpr.find(qn("w:sz")) if rpr is not None else None
        if sz is None:
            sz = self._du_style(style_id, "w:sz")
        b = rpr.find(qn("w:b")) if rpr is not None else None
        if b is None:
            b = self._du_style(style_id, "w:b")
        taille = int(sz.get(qn("w:val"))) if sz is not None and (sz.get(qn("w:val")) or "").isdigit() else self.taille_defaut
        return taille, (_actif(b) if b is not None else self.gras_defaut)


class Structure:
    """titres : paragraphe → niveau ; listes : paragraphe → (« puce » ou « numero », longueur du marqueur tapé)."""

    def __init__(self, corps: list, styles_racine, a_des_titres: bool) -> None:
        self.titres: dict = {}
        self.listes: dict = {}
        props = _Proprietes(styles_racine)
        paragraphes = []  # (paragraphe, texte, taille, gras)
        tailles: Counter = Counter()
        for el in corps:
            if el.tag != qn("w:p"):
                paragraphes.append(None)  # un tableau coupe une suite de lignes numérotées
                continue
            ppr = el.find(qn("w:pPr"))
            if ppr is not None and ppr.find(qn("w:numPr")) is not None:
                paragraphes.append(None)  # vraie liste Word
                continue
            style = _val(ppr, "w:pStyle") if ppr is not None else None
            style = style or props.normal
            morceaux = [(len(_texte(r).strip()), *props.de(r, style)) for r in el.iter(qn("w:r")) if _texte(r).strip()]
            texte = _texte(el).strip()
            if not morceaux:
                paragraphes.append(None)
                continue
            par_taille: Counter = Counter()
            for n, taille, _ in morceaux:
                par_taille[taille] += n
                tailles[taille] += n
            paragraphes.append((el, texte, par_taille.most_common(1)[0][0], all(g for _, _, g in morceaux)))
        if not tailles:
            return
        courant = tailles.most_common(1)[0][0]

        if not a_des_titres:
            candidats = {}
            for i, info in enumerate(paragraphes):
                if info is None:
                    continue
                el, texte, taille, gras = info
                court = len(texte) <= 100 and len(texte.split()) <= 14 and not texte.endswith(_FIN_DE_PHRASE)
                marque = taille >= courant + 2 or (gras and taille >= courant)
                if court and marque and not _PUCE.match(texte) and i + 1 < len(paragraphes):
                    candidats[el] = (texte, taille, gras)
            pleins = sum(1 for p in paragraphes if p is not None)
            if candidats and len(candidats) * 2 <= pleins:
                rangs = sorted({(t, g) for _, t, g in candidats.values()}, reverse=True)
                for el, (texte, taille, gras) in candidats.items():
                    numero = _NUMERO_TITRE.match(texte)
                    self.titres[el] = min(9, numero.group(1).count(".") + 1 if numero else rangs.index((taille, gras)) + 1)

        def numerote(i: int) -> bool:
            info = paragraphes[i] if 0 <= i < len(paragraphes) else None
            return info is not None and info[0] not in self.titres and bool(_NUMERO.match(info[1]))

        for i, info in enumerate(paragraphes):
            if info is None or info[0] in self.titres:
                continue
            el, texte = info[0], _texte(info[0])
            puce = _PUCE.match(texte)
            if puce:
                self.listes[el] = ("puce", puce.end())
            elif numerote(i) and (numerote(i - 1) or numerote(i + 1)):
                self.listes[el] = ("numero", _NUMERO.match(texte).end())

    def niveau(self, el) -> int | None:
        return self.titres.get(el)

    def appliquer(self, source, copie, titres_modele: dict[int, str], listes_modele: dict[str, str]) -> None:
        """Sur la copie d'un paragraphe : le style de titre ou de liste du modèle, marqueur tapé retiré."""
        if source in self.titres:
            style = titres_modele.get(self.titres[source])
            if style:
                poser_style(copie, style)
                for rpr in copie.iter(qn("w:rPr")):  # le modèle décide du gras des titres
                    for b in rpr.findall(qn("w:b")) + rpr.findall(qn("w:bCs")):
                        rpr.remove(b)
        elif source in self.listes:
            genre, longueur = self.listes[source]
            style = listes_modele.get(genre)
            if style:
                poser_style(copie, style)
                _retirer_debut(copie, longueur)

    @property
    def vide(self) -> bool:
        return not self.titres and not self.listes


def poser_style(paragraphe, style_id: str) -> None:
    """Remplace le style du paragraphe (et son éventuel niveau hiérarchique posé à la main)."""
    ppr = paragraphe.find(qn("w:pPr"))
    if ppr is None:
        ppr = etree.Element(qn("w:pPr"))
        paragraphe.insert(0, ppr)
    for ancien in ppr.findall(qn("w:pStyle")) + ppr.findall(qn("w:outlineLvl")):
        ppr.remove(ancien)
    style = etree.Element(qn("w:pStyle"))
    style.set(qn("w:val"), style_id)
    ppr.insert(0, style)


def _retirer_debut(paragraphe, n: int) -> None:
    """Retire les n premiers caractères du texte (le marqueur tapé), même s'ils sont répartis sur plusieurs morceaux."""
    for t in paragraphe.iter(qn("w:t")):
        if n <= 0:
            break
        texte = t.text or ""
        t.text, n = texte[n:], n - len(texte)
        if not t.text:
            t.text = ""
