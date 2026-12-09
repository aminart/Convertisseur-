"""PowerPoint mis au modèle : les diapositives d'une présentation remises dans un modèle (.potx ou .pptx).

Le résultat part du modèle : son masque, ses dispositions, son thème (couleurs, polices) et sa taille de diapositive.
Ses diapositives d'exemple sont retirées. Chaque diapositive du document prend la disposition du modèle qui porte le
même nom, sinon celle qui a les mêmes zones (titre, sous-titre, contenu, image) ; titres et textes vont dans les zones
du modèle, les images, tableaux et formes libres suivent, à l'échelle de la nouvelle taille. Les notes suivent aussi.
Avec un plan (sections.py), les diapositives vont dans les sections PowerPoint du modèle : dans une section qui en
reçoit, les diapositives d'exemple sont remplacées (sauf un titre de section en tête) ; les autres sections restent.
Sans IA : le résultat ne dépend que des deux fichiers (et du plan).
"""
from __future__ import annotations

import copy
import hashlib
import io

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER as PH
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI

from .modele_word import ModeleIllisible, ouvrir_ooxml
from .sections import Titre, associer, compte_rendu, resoudre, valider

_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_RELS = "{%s}" % _R
_P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"


def _a(tag: str) -> str:
    return f"{{{_A}}}{tag}"


def _p(tag: str) -> str:
    return f"{{{_P}}}{tag}"


# Zones d'une disposition, ramenées à quelques genres
_GENRES = {
    PH.CENTER_TITLE: "titre-centre", PH.TITLE: "titre", PH.VERTICAL_TITLE: "titre", PH.SUBTITLE: "sous-titre",
    PH.BODY: "contenu", PH.OBJECT: "contenu", PH.VERTICAL_BODY: "contenu", PH.VERTICAL_OBJECT: "contenu",
    PH.TABLE: "contenu", PH.CHART: "contenu", PH.ORG_CHART: "contenu", PH.MEDIA_CLIP: "contenu",
    PH.PICTURE: "image", PH.BITMAP: "image",
}
# Zone du document → zones du modèle qui peuvent la recevoir, par ordre de préférence
_ACCUEIL = {
    "titre-centre": ("titre-centre", "titre"), "titre": ("titre", "titre-centre"),
    "sous-titre": ("sous-titre", "contenu"), "contenu": ("contenu", "sous-titre"), "image": ("image", "contenu"),
}
_OBJETS = {RT.CHART: "graphique", RT.DIAGRAM_DATA: "SmartArt", RT.DIAGRAM_LAYOUT: "SmartArt",
           RT.DIAGRAM_QUICK_STYLE: "SmartArt", RT.DIAGRAM_COLORS: "SmartArt", RT.OLE_OBJECT: "objet incorporé",
           RT.PACKAGE: "objet incorporé", RT.VIDEO: "vidéo", RT.MEDIA: "son ou vidéo", RT.AUDIO: "son"}
# Mise en forme posée à la main dans le texte, retirée pour que le thème du modèle décide
_RPR_ATTRS = ("sz", "spc", "kern", "baseline")
_RPR_ENFANTS = {_a(t) for t in ("latin", "ea", "cs", "sym", "solidFill", "gradFill", "pattFill", "highlight", "ln", "effectLst")}
_PPR_ENFANTS = {_a(t) for t in ("lnSpc", "spcBef", "spcAft", "buClr", "buSzPct", "buSzPts", "buFont", "buChar", "buAutoNum", "buBlip")}


def _genre(forme) -> str | None:
    if not forme.is_placeholder:
        return None
    return _GENRES.get(forme.placeholder_format.type)


def _zones(formes) -> list[str]:
    return [g for g in (_genre(f) for f in formes if f.is_placeholder) if g]


def _choisir_disposition(diapo, dispositions, titre_devine: bool = False):
    """Même nom de disposition, sinon celle dont les zones ressemblent le plus à celles de la diapositive.

    titre_devine : la diapositive a un titre dans une simple zone de texte, il lui faut une zone de titre."""
    nom = diapo.slide_layout.name.strip().lower()
    for d in dispositions:
        if d.name.strip().lower() == nom and (not titre_devine or {"titre", "titre-centre"} & set(_zones(d.placeholders))):
            return d
    voulues = [g for g, f in ((_genre(f), f) for f in diapo.placeholders) if g and _a_du_contenu(f)]
    if titre_devine:
        voulues.insert(0, "titre")

    def score(d) -> tuple[int, int]:
        offertes = _zones(d.placeholders)
        restantes, bien = list(offertes), 0
        for g in voulues:
            for accueil in _ACCUEIL[g]:
                if accueil in restantes:
                    restantes.remove(accueil)
                    bien += 3 if accueil == g else 1
                    break
            else:
                bien -= 4
        return bien - len(restantes), -len(offertes)

    return max(dispositions, key=score)


def _a_du_contenu(forme) -> bool:
    if forme.has_text_frame and forme.text_frame.text.strip():
        return True
    return forme.shape_type is not None and forme.element.tag != _p("sp")  # image, tableau… dans une zone


def _nettoyer_texte(txbody, zone: bool) -> None:
    for rpr in [e for e in txbody.iter() if e.tag in (_a("rPr"), _a("endParaRPr"), _a("defRPr"))]:
        for attr in _RPR_ATTRS if zone else ():
            rpr.attrib.pop(attr, None)
        for enfant in [e for e in rpr if e.tag in _RPR_ENFANTS and (zone or e.tag in {_a("latin"), _a("ea"), _a("cs")})]:
            rpr.remove(enfant)
    if zone:
        for ppr in txbody.iter(_a("pPr")):
            for attr in ("marL", "indent"):
                ppr.attrib.pop(attr, None)
            for enfant in [e for e in ppr if e.tag in _PPR_ENFANTS]:
                ppr.remove(enfant)


class _Relations:
    def __init__(self, package) -> None:
        self.package = package
        self.images: dict[str, Part] = {}
        self.perdus: dict[str, int] = {}

    def objets(self, element, partie_src) -> list[str]:
        """Ce que la forme contient et qu'on ne sait pas recopier (graphique, SmartArt, vidéo…)."""
        trouves = []
        for noeud in element.iter():
            for attr, valeur in noeud.attrib.items():
                if attr.startswith(_RELS):
                    rel = partie_src.rels.get(valeur)
                    if rel is not None and not rel.is_external and rel.reltype != RT.IMAGE and rel.reltype != RT.SLIDE:
                        trouves.append(_OBJETS.get(rel.reltype, "objet"))
        return trouves

    def _image(self, partie_src, partie):
        cle = hashlib.sha1(partie.blob).hexdigest()
        if cle not in self.images:
            nom = self.package.next_partname(f"/ppt/media/image%d.{partie.partname.ext}")
            self.images[cle] = Part(PackURI(nom), partie.content_type, self.package, partie.blob)
        return self.images[cle]

    def corriger(self, element, partie_src, partie_cible) -> None:
        for noeud in list(element.iter()):
            for attr, valeur in list(noeud.attrib.items()):
                if not attr.startswith(_RELS):
                    continue
                rel = partie_src.rels.get(valeur)
                if rel is not None and rel.is_external:
                    noeud.set(attr, partie_cible.relate_to(rel.target_ref, rel.reltype, is_external=True))
                elif rel is not None and rel.reltype == RT.IMAGE:
                    noeud.set(attr, partie_cible.relate_to(self._image(partie_src, rel.target_part), RT.IMAGE))
                elif noeud.tag in (_a("hlinkClick"), _a("hlinkHover")):  # lien vers une autre diapositive
                    noeud.getparent().remove(noeud)
                    break
                else:
                    del noeud.attrib[attr]


def _ids(arbre) -> int:
    return max((int(e.get("id")) for e in arbre.iter() if e.tag.endswith("}cNvPr") and (e.get("id") or "").isdigit()), default=1)


def _renumeroter(element, arbre) -> None:
    suivant = _ids(arbre) + 1
    for e in element.iter():
        if e.tag.endswith("}cNvPr"):
            e.set("id", str(suivant))
            suivant += 1


def _echelle(element, k: float, dx: int = 0, dy: int = 0, forme=None) -> None:
    """Position et taille explicites (une zone hérite les siennes de sa disposition), mises à l'échelle k et centrées."""
    pr = element.find(_p("spPr"))
    if pr is None:
        pr = element.find(_p("grpSpPr"))
    xfrm = pr.find(_a("xfrm")) if pr is not None else element.find(_p("xfrm"))
    if xfrm is None and forme is not None and pr is not None and forme.width is not None:
        xfrm = etree.SubElement(pr, _a("xfrm"))
        pr.remove(xfrm)
        pr.insert(0, xfrm)
        etree.SubElement(xfrm, _a("off"), x=str(forme.left), y=str(forme.top))
        etree.SubElement(xfrm, _a("ext"), cx=str(forme.width), cy=str(forme.height))
    if xfrm is None:
        return
    off, ext = xfrm.find(_a("off")), xfrm.find(_a("ext"))
    if off is not None:
        off.set("x", str(round(int(off.get("x")) * k) + dx))
        off.set("y", str(round(int(off.get("y")) * k) + dy))
    if ext is not None:
        ext.set("cx", str(round(int(ext.get("cx")) * k)))
        ext.set("cy", str(round(int(ext.get("cy")) * k)))


def _sans_zone(element) -> None:
    for nv in element.iter(_p("nvPr")):
        for ph in nv.findall(_p("ph")):
            nv.remove(ph)


def _placer(element, zone) -> None:
    """Une image ou un tableau d'une zone du document, posé dans la zone du modèle (proportions gardées)."""
    pr = element.find(_p("spPr"))
    xfrm = pr.find(_a("xfrm")) if pr is not None else element.find(_p("xfrm"))
    if xfrm is None:
        return
    ext, off = xfrm.find(_a("ext")), xfrm.find(_a("off"))
    w, h = int(ext.get("cx")), int(ext.get("cy"))
    if not w or not h:
        return
    k = min(zone.width / w, zone.height / h)
    nw, nh = round(w * k), round(h * k)
    off.set("x", str(zone.left + (zone.width - nw) // 2))
    off.set("y", str(zone.top + (zone.height - nh) // 2))
    ext.set("cx", str(nw))
    ext.set("cy", str(nh))


def _ouvrir(document: bytes, modele: bytes, nom_modele: str):
    source = Presentation(ouvrir_ooxml(document, "Cette présentation", "presentationml.template.main+xml",
                                       "presentationml.presentation.main+xml"))
    try:
        cible = Presentation(ouvrir_ooxml(modele, f"Le modèle « {nom_modele} »", "presentationml.template.main+xml",
                                          "presentationml.presentation.main+xml"))
    except ValueError as exc:
        if isinstance(exc, ModeleIllisible):
            raise
        raise ModeleIllisible(f"Le modèle « {nom_modele} » n'est pas un modèle ou une présentation PowerPoint (.potx ou .pptx).") from exc
    return source, cible


def _sections(pres) -> list[tuple[str, list]]:
    """Sections PowerPoint : (nom, diapositives dans l'ordre)."""
    lst = next(pres.part._element.iter(f"{{{_P14}}}sectionLst"), None)
    if lst is None:
        return []
    par_id = {sld.get("id"): diapo for sld, diapo in zip(pres.slides._sldIdLst, pres.slides)}
    return [(sec.get("name") or "Sans nom", [par_id[x.get("id")] for x in sec.iter(f"{{{_P14}}}sldId") if x.get("id") in par_id])
            for sec in lst.findall(f"{{{_P14}}}section")]


def _taille_texte(forme) -> int:
    return max((int(r.get("sz")) for r in forme.element.iter(_a("rPr")) if (r.get("sz") or "").isdigit()), default=0)


def _titre_devine(diapo, hauteur: int):
    """Sans zone de titre remplie : la zone de texte courte (une ligne, 100 caractères) du haut de la diapositive
    (premier tiers), écrite au moins aussi grand que tout autre texte, sert de titre. None sinon."""
    if any(_genre(f) in ("titre", "titre-centre") and f.has_text_frame and f.text_frame.text.strip() for f in diapo.placeholders):
        return None
    textes = [f for f in diapo.shapes if not f.is_placeholder and f.element.tag == _p("sp") and f.has_text_frame
              and f.text_frame.text.strip()]
    candidats = [f for f in textes if f.top is not None and f.top < hauteur * 0.35 and len(f.text_frame.text.strip()) <= 100
                 and sum(1 for p in f.text_frame.paragraphs if p.text.strip()) == 1]
    if not candidats:
        return None
    choisi = max(candidats, key=lambda f: (_taille_texte(f), -f.top))
    if any(_taille_texte(f) > _taille_texte(choisi) for f in textes):
        return None
    return choisi


def _titre_diapo(diapo, i: int, hauteur: int) -> str:
    for forme in diapo.placeholders:
        if _genre(forme) in ("titre", "titre-centre") and forme.text_frame.text.strip():
            return " ".join(forme.text_frame.text.split())
    devine = _titre_devine(diapo, hauteur)
    return " ".join(devine.text_frame.text.split()) if devine is not None else f"Diapositive {i}"


def _parties(source) -> tuple[list[tuple[Titre, list]], bool]:
    """Parties du document : ses sections, sinon chacune de ses diapositives (qui suivent alors celle d'au-dessus)."""
    sections = _sections(source)
    if sections:
        return [(Titre(nom, 1), diapos) for nom, diapos in sections], False
    return [(Titre(_titre_diapo(d, i, source.slide_height), 1), [d]) for i, d in enumerate(source.slides, 1)], True


def sections_ppt(document: bytes, modele: bytes, nom_modele: str) -> tuple[list[Titre], list[Titre], list]:
    """Sections du modèle, parties du document, et le plan proposé."""
    source, cible = _ouvrir(document, modele, nom_modele)
    sections = [Titre(nom, 1) for nom, _ in _sections(cible)]
    parties, par_diapo = _parties(source)
    return sections, [t for t, _ in parties], associer([t for t, _ in parties], sections, suite_sans_niveau=par_diapo)


def _en_tete_de_section(diapo) -> bool:
    return diapo.slide_layout._element.get("type") == "secHead"


def appliquer_modele_ppt(document: bytes, modele: bytes, nom_modele: str,
                         debut: int = 1, plan: list | None = None) -> tuple[bytes, list[str], list[str]]:
    source, cible = _ouvrir(document, modele, nom_modele)

    liste = cible.slides._sldIdLst
    total_modele = len(liste)
    if plan is None:
        # Diapositives du modèle gardées avant « debut » (couverture…), les autres retirées (et les sections qui les citaient)
        gardees = min(debut - 1, total_modele)
        exemples = total_modele - gardees
        for sld in list(liste)[gardees:]:
            rid = sld.get(f"{_RELS}id")
            liste.remove(sld)
            cible.part.drop_rel(rid)
        a_copier = [(d, None) for d in source.slides]
    else:
        gardees, exemples, debut = 0, 0, 1
        sections_tpl = _sections(cible)
        parties, _ = _parties(source)
        effectif = resoudre(valider(plan, len(parties), len(sections_tpl)))
        a_copier = [(d, section) for (_, diapos), (section, _) in zip(parties, effectif) if section is not None for d in diapos]
    for el in list(cible.part._element.iter()):
        if etree.QName(el).localname == "custShowLst" or (plan is None and etree.QName(el).localname == "sectionLst"):
            parent = el.getparent()
            (parent.getparent() if etree.QName(parent).localname == "ext" else parent).remove(
                parent if etree.QName(parent).localname == "ext" else el)

    dispositions = [d for m in cible.slide_masters for d in m.slide_layouts]
    # Autre taille de diapositive : tout à la même échelle (sans déformer), centré
    k = min(cible.slide_width / source.slide_width, cible.slide_height / source.slide_height) if source.slide_width else 1
    dx, dy = round((cible.slide_width - source.slide_width * k) / 2), round((cible.slide_height - source.slide_height * k) / 2)
    relations = _Relations(cible.part.package)
    utilisees: dict[str, int] = {}
    hors_zone = 0
    recues: dict[int, list] = {}

    titres_devines = 0
    for diapo, section in a_copier:
        devine = _titre_devine(diapo, source.slide_height)
        devine = devine.element if devine is not None else None
        disposition = _choisir_disposition(diapo, dispositions, devine is not None)
        utilisees[disposition.name] = utilisees.get(disposition.name, 0) + 1
        nouvelle = cible.slides.add_slide(disposition)
        if diapo._element.get("show") == "0":
            nouvelle._element.set("show", "0")
        arbre = nouvelle.shapes._spTree
        remplies: set[int] = set()  # zones du modèle déjà remplies (par leur numéro)

        def zone_pour(genre):
            for accueil in _ACCUEIL[genre]:
                for z in nouvelle.placeholders:
                    if z.placeholder_format.idx not in remplies and _genre(z) == accueil:
                        return z
            return None

        for forme in diapo.shapes:
            perdus = relations.objets(forme.element, diapo.part)
            if perdus:
                for quoi in perdus[:1]:
                    relations.perdus[quoi] = relations.perdus.get(quoi, 0) + 1
                continue
            genre = _genre(forme)
            if genre and not _a_du_contenu(forme):
                continue  # zone vide du document : celle du modèle reste vide (et sera retirée)
            zone = zone_pour(genre) if genre else None
            if forme.element is devine:  # titre écrit dans une simple zone de texte : dans la zone de titre du modèle
                zone = zone_pour("titre")
                genre = "titre" if zone is not None else None
                titres_devines += zone is not None
            if zone is not None and forme.element.tag == _p("sp") and forme.has_text_frame:
                remplies.add(zone.placeholder_format.idx)
                corps = zone.text_frame._txBody
                for p in corps.findall(_a("p")):
                    corps.remove(p)
                for p in forme.text_frame._txBody.findall(_a("p")):
                    copie = copy.deepcopy(p)
                    relations.corriger(copie, diapo.part, nouvelle.part)
                    corps.append(copie)
                _nettoyer_texte(corps, True)
                continue
            copie = copy.deepcopy(forme.element)
            relations.corriger(copie, diapo.part, nouvelle.part)
            if genre:
                _sans_zone(copie)
                _echelle(copie, 1, forme=forme)
                if zone is not None:  # image ou tableau posé dans la zone du modèle
                    remplies.add(zone.placeholder_format.idx)
                    _placer(copie, zone)
                else:
                    _echelle(copie, k, dx, dy)
                    hors_zone += 1
            else:
                _echelle(copie, k, dx, dy)
            for corps in copie.iter(_p("txBody")):
                _nettoyer_texte(corps, bool(genre))
            _renumeroter(copie, arbre)
            arbre.append(copie)

        # Zones du modèle restées vides : retirées (elles afficheraient « Cliquez pour ajouter un titre »)
        for z in list(nouvelle.placeholders):
            if z.placeholder_format.idx not in remplies and _genre(z):
                z.element.getparent().remove(z.element)

        if diapo.has_notes_slide:
            texte = diapo.notes_slide.notes_text_frame.text if diapo.notes_slide.notes_text_frame is not None else ""
            if texte.strip():
                nouvelle.notes_slide.notes_text_frame.text = texte
        if section is not None:
            recues.setdefault(section, []).append(liste[-1])

    if plan is not None and sections_tpl:
        exemples = _ranger(cible, liste, sections_tpl, recues)

    for attr in ("title", "subject", "author", "keywords", "category", "comments"):
        valeur = getattr(source.core_properties, attr)
        if valeur:
            setattr(cible.core_properties, attr, valeur)

    sortie = io.BytesIO()
    cible.save(sortie)

    n = len(a_copier)
    detail = ", ".join(f"« {nom} » ({k})" for nom, k in sorted(utilisees.items(), key=lambda x: -x[1]))
    rapport = [f"{n} diapositive(s) remise(s) dans le modèle « {nom_modele} » : masque, thème, polices et couleurs du modèle."]
    if detail:
        rapport.append(f"Dispositions utilisées : {detail}.")
    if titres_devines:
        rapport.append(f"Titre de {titres_devines} diapositive(s) reconnu (zone de texte en haut, la plus grande), "
                       "mis dans la zone de titre du modèle.")
    avertissements = []
    if gardees:
        rapport.append(f"Diapositive(s) 1 à {gardees} du modèle gardée(s) ; le document commence diapositive {gardees + 1}."
                       if gardees > 1 else "Diapositive 1 du modèle gardée ; le document commence diapositive 2.")
    if debut > total_modele + 1:
        avertissements.append(f"Le modèle n'a que {total_modele} diapositive(s) : le document commence juste après, "
                              f"diapositive {total_modele + 1}.")
    if exemples:
        rapport.append(f"{exemples} diapositive(s) d'exemple du modèle retirée(s).")
    if plan is not None and not sections_tpl:
        avertissements.append("Le modèle n'a pas de sections PowerPoint : rien n'a été rangé.")
    if hors_zone:
        avertissements.append(f"{hors_zone} élément(s) sans zone correspondante dans la disposition choisie : gardé(s) à leur place.")
    if plan is not None:
        r, a = compte_rendu([Titre(nom, 1) for nom, _ in sections_tpl], [t for t, _ in parties], effectif)
        rapport += r
        avertissements += a
    for quoi, nombre in sorted(relations.perdus.items()):
        avertissements.append(f"{nombre} {quoi}(s) non repris : ils ne se recopient pas d'un fichier à l'autre. Collez-les à la main.")
    if k != 1 or dx or dy:
        rapport.append("Le modèle n'a pas la même taille de diapositive : images et formes libres mises à l'échelle, sans déformation.")
    return sortie.getvalue(), rapport, avertissements


def _ranger(cible, liste, sections_tpl, recues: dict[int, list]) -> int:
    """Diapositives nouvelles mises dans leur section ; dans ces sections, les exemples retirés (sauf un titre de
    section en tête). Rend le nombre de diapositives d'exemple retirées."""
    par_id = {sld.get("id"): sld for sld in liste}
    retirees = 0
    finales: list[list] = []
    for i, (_, diapos) in enumerate(sections_tpl):
        slds = [par_id[str(d.slide_id)] for d in diapos]
        if i in recues:
            garde = slds[:1] if diapos and _en_tete_de_section(diapos[0]) else []
            for sld in slds[len(garde):]:
                rid = sld.get(f"{_RELS}id")
                liste.remove(sld)
                cible.part.drop_rel(rid)
                retirees += 1
            slds = garde + recues[i]
        finales.append(slds)
    dans_une_section = {s.get("id") for slds in finales for s in slds}
    ordre = [s for s in liste if s.get("id") not in dans_une_section] + [s for slds in finales for s in slds]
    for sld in list(liste):
        liste.remove(sld)
    for sld in ordre:
        liste.append(sld)
    lst = next(cible.part._element.iter(f"{{{_P14}}}sectionLst"))
    for section, slds in zip(lst.findall(f"{{{_P14}}}section"), finales):
        ids = section.find(f"{{{_P14}}}sldIdLst")
        if ids is None:
            ids = etree.SubElement(section, f"{{{_P14}}}sldIdLst")
        for ancien in list(ids):
            ids.remove(ancien)
        for sld in slds:
            etree.SubElement(ids, f"{{{_P14}}}sldId").set("id", sld.get("id"))
    return retirees
