"""Word mis au modèle : le contenu d'un document Word remis dans un modèle (.dotx ou .docx).

Le résultat part du modèle : ses styles, polices, couleurs, marges, en-têtes et pieds de page. Le corps du modèle (texte
d'exemple) est remplacé par celui du document. Chaque paragraphe garde son rôle : un style que le modèle connaît (même
nom, comme « Titre 1 ») prend l'apparence du modèle ; un style propre au document prend celle du style du modèle dont il
dérive (ou est repris tel quel si l'on garde la mise en forme). Les images, liens, listes, tableaux et notes suivent.
Sans IA : le résultat ne dépend que des deux fichiers.
"""
from __future__ import annotations

import copy
import io
import zipfile
from typing import Any

from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml.ns import qn
from docx.styles import BabelFish
from lxml import etree

_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_RELS = "{%s}" % _R

# Mise en forme posée à la main, retirée pour que le modèle décide (gras, italique, souligné… restent)
_RPR_RETIRES = {qn(f"w:{t}") for t in ("rFonts", "sz", "szCs", "color", "highlight", "shd", "kern", "w", "spacing",
                                       "effect", "outline", "shadow", "emboss", "imprint", "fitText")}
_PPR_RETIRES = {qn(f"w:{t}") for t in ("spacing", "ind", "shd", "pBdr")}
# Objets qu'on ne sait pas recopier d'un fichier à l'autre (ils ont leurs propres parties) : retirés, et signalés
_OBJETS = {RT.CHART: "graphique", RT.DIAGRAM_DATA: "SmartArt", RT.DIAGRAM_LAYOUT: "SmartArt",
           RT.DIAGRAM_QUICK_STYLE: "SmartArt", RT.DIAGRAM_COLORS: "SmartArt", RT.OLE_OBJECT: "objet incorporé",
           RT.PACKAGE: "objet incorporé"}
_CONTENEURS = {qn("w:drawing"), qn("w:object"), qn("w:pict"), f"{{{_MC}}}AlternateContent"}


class ModeleIllisible(ValueError):
    pass


def ouvrir_ooxml(data: bytes, quoi: str, modele: str, document: str):
    """Les modèles (.dotx, .potx) ont un autre type de contenu que les documents : on le corrige pour les ouvrir."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zin:
            noms = zin.namelist()
            if "[Content_Types].xml" not in noms:
                raise zipfile.BadZipFile
            sortie = io.BytesIO()
            with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as zout:
                for nom in noms:
                    contenu = zin.read(nom)
                    if nom == "[Content_Types].xml":
                        contenu = contenu.replace(modele.encode(), document.encode())
                    zout.writestr(nom, contenu)
    except zipfile.BadZipFile as exc:
        raise ModeleIllisible(f"{quoi} n'est pas lisible : il est peut-être abîmé ou protégé par un mot de passe.") from exc
    return io.BytesIO(sortie.getvalue())


def _affiche(nom: str) -> str:
    """Nom d'un style tel que Word l'écrit dans le fichier (« heading 1 ») → tel que python-docx l'affiche (« Heading 1 »)."""
    return BabelFish.internal2ui(nom)


def _val(el, tag: str) -> str | None:
    enfant = el.find(qn(tag))
    return enfant.get(qn("w:val")) if enfant is not None else None


class _Listes:
    """Recopie dans le modèle les définitions de listes (puces, numéros) utilisées par le document."""

    def __init__(self, source, cible) -> None:
        self.src = source.part.numbering_part.element
        self.tpl = cible.part.numbering_part.element
        self.nums: dict[str, str] = {"0": "0"}
        self.abstraits: dict[str, str] = {}

    def _suivant(self, tag: str, attr: str) -> int:
        return max((int(e.get(qn(attr))) for e in self.tpl.findall(qn(tag)) if (e.get(qn(attr)) or "").isdigit()), default=0) + 1

    def num(self, num_id: str) -> str | None:
        if num_id in self.nums:
            return self.nums[num_id]
        num = next((n for n in self.src.findall(qn("w:num")) if n.get(qn("w:numId")) == num_id), None)
        if num is None:
            return None
        abstrait = _val(num, "w:abstractNumId")
        if abstrait not in self.abstraits:
            definition = next((a for a in self.src.findall(qn("w:abstractNum")) if a.get(qn("w:abstractNumId")) == abstrait), None)
            if definition is None:
                return None
            definition = copy.deepcopy(definition)
            nouveau = str(self._suivant("w:abstractNum", "w:abstractNumId"))
            definition.set(qn("w:abstractNumId"), nouveau)
            for lien in definition.findall(qn("w:numStyleLink")) + definition.findall(qn("w:styleLink")):
                definition.remove(lien)
            premier_num = self.tpl.find(qn("w:num"))  # les définitions vont avant les listes
            if premier_num is not None:
                premier_num.addprevious(definition)
            else:
                self.tpl.append(definition)
            self.abstraits[abstrait] = nouveau
        copie = copy.deepcopy(num)
        nouveau_num = str(self._suivant("w:num", "w:numId"))
        copie.set(qn("w:numId"), nouveau_num)
        copie.find(qn("w:abstractNumId")).set(qn("w:val"), self.abstraits[abstrait])
        self.tpl.append(copie)
        self.nums[num_id] = nouveau_num
        return nouveau_num

    def corriger(self, element) -> None:
        for num_pr in element.iter(qn("w:numPr")):
            num_id = num_pr.find(qn("w:numId"))
            if num_id is None:
                continue
            nouveau = self.num(num_id.get(qn("w:val")))
            if nouveau is None:
                num_pr.getparent().remove(num_pr)
            else:
                num_id.set(qn("w:val"), nouveau)


class _Styles:
    """Style du document → style du modèle : même nom, sinon le style dont il dérive, sinon recopié du document."""

    def __init__(self, source, cible, listes: _Listes, garder: bool) -> None:
        self.src = {s.get(qn("w:styleId")): s for s in source.styles.element.findall(qn("w:style"))}
        self.tpl_racine = cible.styles.element
        self.tpl_ids = {s.get(qn("w:styleId")) for s in self.tpl_racine.findall(qn("w:style"))}
        self.tpl_noms = {(s.get(qn("w:type")), (_val(s, "w:name") or "").lower()): s.get(qn("w:styleId"))
                         for s in self.tpl_racine.findall(qn("w:style"))}
        self.listes, self.garder = listes, garder
        self.ids: dict[str, str | None] = {}
        self.derives: dict[str, str] = {}  # nom du style du document → nom du style du modèle
        self.recopies: list[str] = []

    def _nom(self, style_id: str) -> str:
        el = self.src.get(style_id)
        return _affiche(_val(el, "w:name") or style_id) if el is not None else style_id

    def _recopier(self, style_id: str, el) -> str:
        nouveau = style_id
        while nouveau in self.tpl_ids:
            nouveau += "Doc"
        self.ids[style_id] = nouveau  # avant les liens : un style peut renvoyer à lui-même
        copie = copy.deepcopy(el)
        copie.set(qn("w:styleId"), nouveau)
        for tag in ("w:basedOn", "w:next", "w:link"):
            lien = copie.find(qn(tag))
            if lien is not None:
                cible = self.id(lien.get(qn("w:val")))
                if cible:
                    lien.set(qn("w:val"), cible)
                else:
                    copie.remove(lien)
        self.listes.corriger(copie)
        self.tpl_racine.append(copie)
        self.tpl_ids.add(nouveau)
        self.recopies.append(self._nom(style_id))
        return nouveau

    def id(self, style_id: str | None) -> str | None:
        if not style_id:
            return None
        if style_id in self.ids:
            return self.ids[style_id]
        el = self.src.get(style_id)
        if el is None:
            self.ids[style_id] = None
            return None
        cle = (el.get(qn("w:type")), (_val(el, "w:name") or "").lower())
        if cle in self.tpl_noms:
            self.ids[style_id] = self.tpl_noms[cle]
            return self.ids[style_id]
        if self.garder or cle[0] == "table":  # un tableau sans son style perdrait ses bordures
            return self._recopier(style_id, el)
        # Le style dont il dérive, s'il existe dans le modèle (« Mon titre » basé sur « Titre 1 » → Titre 1)
        parent = _val(el, "w:basedOn")
        self.ids[style_id] = None  # protège des boucles
        trouve = self.id(parent)
        self.ids[style_id] = trouve
        if trouve:
            nom_tpl = next((n for (t, n), i in self.tpl_noms.items() if i == trouve and t == cle[0]), trouve)
            self.derives.setdefault(self._nom(style_id), _affiche(nom_tpl))
        else:
            self.derives.setdefault(self._nom(style_id), "Normal")
        return trouve


def _nettoyer(element, garder: bool, sect_modele) -> int:
    """Mise en forme manuelle retirée (si demandé) ; sections intérieures alignées sur le modèle. Rend le nombre de sauts de section."""
    if not garder:
        for rpr in element.iter(qn("w:rPr")):
            for enfant in [e for e in rpr if e.tag in _RPR_RETIRES]:
                rpr.remove(enfant)
        for ppr in element.iter(qn("w:pPr")):
            for enfant in [e for e in ppr if e.tag in _PPR_RETIRES]:
                ppr.remove(enfant)
        for tag, retires in (("w:tblPr", ("w:tblBorders", "w:shd")), ("w:tcPr", ("w:tcBorders", "w:shd"))):
            for pr in element.iter(qn(tag)):
                for enfant in [e for e in pr if e.tag in {qn(r) for r in retires}]:
                    pr.remove(enfant)
    sections = 0
    for sect in list(element.iter(qn("w:sectPr"))):
        sections += 1
        for ref in sect.findall(qn("w:headerReference")) + sect.findall(qn("w:footerReference")):
            sect.remove(ref)  # en-têtes et pieds : ceux du modèle
        if sect_modele is not None and not garder:
            for tag in ("w:pgMar",):
                ancien, modele = sect.find(qn(tag)), sect_modele.find(qn(tag))
                if ancien is not None and modele is not None:
                    ancien.addnext(copy.deepcopy(modele))
                    sect.remove(ancien)
            taille, modele = sect.find(qn("w:pgSz")), sect_modele.find(qn("w:pgSz"))
            if taille is not None and modele is not None:
                paysage = taille.get(qn("w:orient")) == "landscape"
                w, h = modele.get(qn("w:w")), modele.get(qn("w:h"))
                if w and h:
                    petit, grand = sorted((int(w), int(h)))
                    taille.set(qn("w:w"), str(grand if paysage else petit))
                    taille.set(qn("w:h"), str(petit if paysage else grand))
    return sections


class _Relations:
    """Images et liens du document rattachés au modèle ; graphiques et objets incorporés retirés (et comptés)."""

    def __init__(self, source_part, cible_part) -> None:
        self.src, self.tpl = source_part, cible_part
        self.copies: dict[str, str] = {}
        self.perdus: dict[str, int] = {}

    def _image(self, rel) -> str:
        if rel.rId not in self.copies:
            partie = rel.target_part
            try:
                rid, _ = self.tpl.get_or_add_image(io.BytesIO(partie.blob))
            except Exception:  # format que python-docx ne reconnaît pas (EMF, WMF…) : recopié tel quel
                extension = partie.partname.ext
                nom = self.tpl.package.next_partname(f"/word/media/image%d.{extension}")
                rid = self.tpl.relate_to(Part(PackURI(nom), partie.content_type, partie.blob, self.tpl.package), RT.IMAGE)
            self.copies[rel.rId] = rid
        return self.copies[rel.rId]

    def corriger(self, element) -> None:
        a_retirer = []
        for noeud in element.iter():
            for attr, valeur in list(noeud.attrib.items()):
                if not attr.startswith(_RELS):
                    continue
                rel = self.src.rels.get(valeur)
                if rel is None:
                    del noeud.attrib[attr]
                elif rel.is_external:
                    noeud.set(attr, self.tpl.relate_to(rel.target_ref, rel.reltype, is_external=True))
                elif rel.reltype == RT.IMAGE:
                    noeud.set(attr, self._image(rel))
                else:
                    quoi = _OBJETS.get(rel.reltype, "objet")
                    conteneur, parent = None, noeud
                    while parent is not None:  # le plus haut conteneur (AlternateContent englobe dessin et repli)
                        if parent.tag in _CONTENEURS:
                            conteneur = parent
                        parent = parent.getparent()
                    if conteneur is not None:
                        a_retirer.append(conteneur)
                    else:
                        del noeud.attrib[attr]
                    self.perdus[quoi] = self.perdus.get(quoi, 0) + 1
        for el in a_retirer:
            if el.getparent() is not None:
                el.getparent().remove(el)


def _partie_xml(part, reltype):
    """La partie liée (notes de bas de page…) et son XML, que python-docx ne lit pas : (partie, racine) ou None."""
    try:
        liee = part.part_related_by(reltype)
    except KeyError:
        return None
    return liee, etree.fromstring(liee.blob)


class _Notes:
    """Notes de bas et de fin de page : recopiées dans celles du modèle, ou mises entre parenthèses dans le texte."""

    def __init__(self, source_part, cible_part, nettoyer) -> None:
        self.nettoyer = nettoyer
        self.genres = {}
        for genre, reltype in (("footnote", RT.FOOTNOTES), ("endnote", RT.ENDNOTES)):
            src, tpl = _partie_xml(source_part, reltype), _partie_xml(cible_part, reltype)
            self.genres[genre] = (src, tpl)
        self.en_ligne = 0

    def corriger(self, element) -> None:
        for genre, (src, tpl) in self.genres.items():
            for ref in list(element.iter(qn(f"w:{genre}Reference"))):
                note_id = ref.get(qn("w:id"))
                note = next((n for n in src[1].findall(qn(f"w:{genre}")) if n.get(qn("w:id")) == note_id), None) if src else None
                run = ref.getparent()
                if note is None:
                    run.remove(ref)
                    continue
                copie = copy.deepcopy(note)
                for noeud in copie.iter():  # les notes ne gardent pas leurs liens ni leurs images
                    for attr in [a for a in noeud.attrib if a.startswith(_RELS)]:
                        del noeud.attrib[attr]
                self.nettoyer(copie)
                if tpl is not None:
                    nouveau = str(max((int(n.get(qn("w:id"))) for n in tpl[1].findall(qn(f"w:{genre}"))), default=0) + 1)
                    copie.set(qn("w:id"), nouveau)
                    tpl[1].append(copie)
                    ref.set(qn("w:id"), nouveau)
                else:
                    texte = "".join(t.text or "" for t in copie.iter(qn("w:t"))).strip()
                    run.remove(ref)
                    t = etree.SubElement(run, qn("w:t"))
                    t.text = f" ({texte})"
                    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    self.en_ligne += 1

    def enregistrer(self) -> None:
        for _, tpl in self.genres.values():
            if tpl is not None:
                tpl[0]._blob = etree.tostring(tpl[1], xml_declaration=True, encoding="UTF-8", standalone=True)


def _actif(el) -> bool:
    return el is not None and el.get(qn("w:val")) not in ("0", "false", "off")


def _pages(elements) -> tuple[list[int], int]:
    """Page où commence chaque élément du corps, et nombre de pages.

    Un fichier Word ne contient pas ses pages : on suit les marques que Word enregistre là où chaque page commençait au
    dernier affichage. Sans elles (fichier fait par un autre outil), on compte les sauts de page et de section."""
    rendus = any(True for el in elements for _ in el.iter(qn("w:lastRenderedPageBreak")))
    page, debuts = 1, []
    for i, el in enumerate(elements):
        if rendus:
            texte_vu, au_debut, n = False, False, 0
            for x in el.iter():
                if x.tag == qn("w:t") and (x.text or "").strip():
                    texte_vu = True
                elif x.tag == qn("w:lastRenderedPageBreak"):
                    au_debut = au_debut or (not texte_vu and n == 0)
                    n += 1
            if au_debut:
                page += 1
                n -= 1
            debuts.append(page)
            page += n
            continue
        ppr = el.find(qn("w:pPr"))
        if i and ppr is not None and _actif(ppr.find(qn("w:pageBreakBefore"))):
            page += 1
        debuts.append(page)
        page += sum(1 for br in el.iter(qn("w:br")) if br.get(qn("w:type")) == "page")
        page += sum(1 for sect in el.iter(qn("w:sectPr")) if _val(sect, "w:type") != "continuous")
    return debuts, page


def _finit_par_un_saut(el) -> bool:
    """L'élément se termine par un saut de page ou de section : la suite commence d'elle-même sur une nouvelle page."""
    ppr = el.find(qn("w:pPr"))
    if ppr is not None and ppr.find(qn("w:sectPr")) is not None and _val(ppr.find(qn("w:sectPr")), "w:type") != "continuous":
        return True
    dernier = None
    for x in el.iter(qn("w:br"), qn("w:t")):
        dernier = x if x.tag == qn("w:br") and x.get(qn("w:type")) == "page" else (dernier if not (x.text or "").strip() else None)
    return dernier is not None


def _garder_debut(corps, sect_modele, debut: int) -> tuple[int, int]:
    """Garde les pages du modèle avant la page « debut » (couverture, sommaire…) et retire le reste.

    Rend (pages gardées, pages du modèle)."""
    elements = [e for e in corps if e is not sect_modele]
    debuts, total = _pages(elements)
    gardes = [e for e, p in zip(elements, debuts) if p < debut] if debut > 1 else []
    for el in elements:
        if el not in gardes:
            corps.remove(el)
    if gardes and not _finit_par_un_saut(gardes[-1]):
        saut = etree.SubElement(corps, qn("w:p"))
        etree.SubElement(etree.SubElement(saut, qn("w:r")), qn("w:br")).set(qn("w:type"), "page")
        gardes[-1].addnext(saut)
    return (min(debut - 1, total) if gardes else 0), total


def appliquer_modele_word(document: bytes, modele: bytes, nom_modele: str, garder: bool = False,
                          debut: int = 1) -> tuple[bytes, list[str], list[str]]:
    source = Document(ouvrir_ooxml(document, "Ce document Word", "wordprocessingml.template.main+xml", "wordprocessingml.document.main+xml"))
    try:
        cible = Document(ouvrir_ooxml(modele, f"Le modèle « {nom_modele} »", "wordprocessingml.template.main+xml",
                                      "wordprocessingml.document.main+xml"))
    except ValueError as exc:
        if isinstance(exc, ModeleIllisible):
            raise
        raise ModeleIllisible(f"Le modèle « {nom_modele} » n'est pas un modèle ou un document Word (.dotx ou .docx).") from exc

    corps_tpl = cible.element.body
    sect_modele = corps_tpl.find(qn("w:sectPr"))
    pages_gardees, pages_modele = _garder_debut(corps_tpl, sect_modele, debut)

    listes = _Listes(source, cible)
    styles = _Styles(source, cible, listes, garder)
    relations = _Relations(source.part, cible.part)
    sections = 0

    def nettoyer(el) -> None:
        nonlocal sections
        for tag, kind in (("w:pStyle", "p"), ("w:rStyle", "r"), ("w:tblStyle", "t")):
            for ref in list(el.iter(qn(tag))):
                nouveau = styles.id(ref.get(qn("w:val")))
                if nouveau:
                    ref.set(qn("w:val"), nouveau)
                else:
                    ref.getparent().remove(ref)
        listes.corriger(el)
        sections += _nettoyer(el, garder, sect_modele)

    notes = _Notes(source.part, cible.part, lambda el: (nettoyer(el), relations.corriger(el)))
    commentaires = 0
    compte = {"p": 0, "tbl": 0}
    for enfant in source.element.body:
        if enfant.tag == qn("w:sectPr"):
            continue
        copie = copy.deepcopy(enfant)
        for tag in ("w:commentRangeStart", "w:commentRangeEnd", "w:commentReference"):
            for el in list(copie.iter(qn(tag))):
                commentaires += tag == "w:commentReference"
                el.getparent().remove(el)
        notes.corriger(copie)
        nettoyer(copie)
        relations.corriger(copie)
        if sect_modele is not None:
            sect_modele.addprevious(copie)
        else:
            corps_tpl.append(copie)
        nom = etree.QName(enfant).localname
        if nom in compte:
            compte[nom] += 1
    notes.enregistrer()

    for attr in ("title", "subject", "author", "keywords", "category", "comments"):
        valeur = getattr(source.core_properties, attr)
        if valeur:
            setattr(cible.core_properties, attr, valeur)

    sortie = io.BytesIO()
    cible.save(sortie)

    images = len(relations.copies)
    rapport = [f"Document remis dans le modèle « {nom_modele} » : {compte['p']} paragraphe(s), {compte['tbl']} tableau(x), "
               f"{images} image(s). Styles, polices, marges, en-têtes et pieds de page viennent du modèle."]
    avertissements = []
    if pages_gardees:
        rapport.append(f"Page(s) 1 à {pages_gardees} du modèle gardée(s) ; le document commence page {pages_gardees + 1}."
                       if pages_gardees > 1 else "Page 1 du modèle gardée ; le document commence page 2.")
    if debut > pages_modele + 1:
        avertissements.append(f"Le modèle n'a que {pages_modele} page(s) : le document commence juste après, page {pages_modele + 1}.")
    if styles.derives:
        liste = ", ".join(f"« {a} » → « {b} »" for a, b in list(styles.derives.items())[:8])
        avertissements.append(f"Styles absents du modèle, remplacés par le plus proche : {liste}"
                              f"{'…' if len(styles.derives) > 8 else ''}.")
    if styles.recopies:
        liste = ", ".join(f"« {s} »" for s in styles.recopies[:8])
        avertissements.append(f"Styles absents du modèle, repris du document : {liste}{'…' if len(styles.recopies) > 8 else ''}.")
    for quoi, n in sorted(relations.perdus.items()):
        avertissements.append(f"{n} {quoi}(s) non repris : ils ne se recopient pas d'un fichier à l'autre. Collez-les à la main.")
    if commentaires:
        avertissements.append(f"{commentaires} commentaire(s) retiré(s).")
    if notes.en_ligne:
        avertissements.append(f"Le modèle n'a pas de notes de bas de page : {notes.en_ligne} note(s) mise(s) entre parenthèses dans le texte.")
    if sections:
        avertissements.append(f"{sections} saut(s) de section gardé(s), avec les en-têtes, pieds de page et marges du modèle.")
    return sortie.getvalue(), rapport, avertissements


def options_modele(options: dict[str, Any]) -> tuple[str, bytes]:
    modele = options.get("modele")
    if not modele:
        raise ValueError("Choisissez d'abord un modèle dans les options.")
    return modele
