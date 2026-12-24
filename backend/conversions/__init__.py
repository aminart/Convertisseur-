"""Catalogue des conversions : pour chaque format d'arrivée, les formats de départ acceptés, les options et la fonction.

Toutes les conversions se font sur ce poste, sans IA et sans connexion : le résultat ne dépend que du fichier.
"""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any, Callable

from .documents import markdown_to_docx, markdown_to_html, markdown_to_pptx
from .drawio_fichier import NotADrawioFile, looks_like_drawio_image
from .drawio_mapline import convert_to_bytes as drawio_to_mapline
from .images import IMAGE_SOURCES, convert_image
from .mapline_markdown import NotAMaplineFile
from .modele_ppt import appliquer_modele_ppt, sections_ppt
from .modele_word import appliquer_modele_word, options_modele, sections_word
from .tableurs import SEPARATEURS, csv_to_csv, csv_to_json, csv_to_xlsx, decode_text, json_to_csv, json_to_xlsx, xlsx_to_csv, xlsx_to_json
from .vers_drawio import NotConvertible, extract_drawio, mapline_to_drawio
from .vers_markdown import SUPPORTED_EXTENSIONS as MARKDOWN_SOURCES, convert_to_markdown

# Erreurs attendues : le fichier ne convient pas. Leur message est montré tel quel.
ConversionError = (NotADrawioFile, NotAMaplineFile, NotConvertible, ValueError)


@dataclass
class Resultat:
    fichiers: list[tuple[str, bytes]]
    rapport: list[str] = field(default_factory=list)  # ce que la conversion a donné
    avertissements: list[str] = field(default_factory=list)  # ce qui a été laissé de côté
    apercu: str | None = None  # texte affiché dans l'interface (Markdown, CSV, JSON)


@dataclass(frozen=True)
class Choix:
    valeur: str
    libelle: str


@dataclass(frozen=True)
class Option:
    id: str
    libelle: str
    type: str  # "choix", "case", "nombre" (entier à partir de 1) ou "fichier" (un second fichier, comme un modèle)
    defaut: Any
    choix: tuple[Choix, ...] = ()
    aide: str = ""
    accepte: tuple[str, ...] = ()  # pour « fichier » : extensions acceptées
    masque_si: str = ""  # option « case » qui, cochée, rend celle-ci sans objet (l'interface la cache)


@dataclass(frozen=True)
class Cible:
    id: str
    libelle: str
    extension: str
    famille: str
    description: str
    pour: tuple[str, ...]
    sources: frozenset[str]
    convertir: Callable[[bytes, str, str, dict[str, Any]], Resultat]
    options: tuple[Option, ...] = ()
    # Mise au modèle : sections du modèle, parties du document et plan proposé (pour la vérification avant conversion)
    sections: Callable[[bytes, bytes, str], tuple[list, list, list]] | None = None

    def lire_options(self, brutes: dict[str, Any]) -> dict[str, Any]:
        """Options reçues de l'interface, vérifiées ; les absentes prennent leur valeur par défaut."""
        lues: dict[str, Any] = {}
        for option in self.options:
            if option.type == "fichier":  # reçu à part (voir l'API), jamais dans les options en JSON
                continue
            valeur = brutes.get(option.id, option.defaut)
            if option.type == "case":
                valeur = bool(valeur)
            elif option.type == "nombre":
                if isinstance(valeur, bool) or not isinstance(valeur, (int, str)) or not str(valeur).strip().isdigit() \
                        or not 1 <= int(valeur) <= 9999:
                    raise ValueError(f"Option « {option.libelle} » : un nombre entier à partir de 1 est attendu ({valeur}).")
                valeur = int(valeur)
            elif valeur not in [c.valeur for c in option.choix]:
                raise ValueError(f"Option « {option.libelle} » : valeur inconnue ({valeur}).")
            lues[option.id] = valeur
        return lues


def _aucun_texte(extension: str) -> str:
    if extension == ".pdf":
        return ("Ce PDF ne contient pas de texte : c'est sans doute un document scanné (des images de pages). Il faut "
                "d'abord le passer dans un logiciel de reconnaissance de texte (OCR), par exemple « Reconnaître le "
                "texte » dans Acrobat.")
    return "Aucun texte n'a été trouvé dans ce fichier : il est peut-être vide, ou ne contient que des images."


# Fichiers Office (des .zip) : au-delà, la décompression saturerait la mémoire (« bombe de décompression »)
OFFICE = {".docx", ".dotx", ".pptx", ".potx", ".xlsx"}
DECOMPRESSE_MAX = 1024 * 1024 * 1024  # 1 Go une fois décompressé
ENTREES_MAX = 20_000


def archive_suspecte(contenu: bytes, extension: str) -> str | None:
    """Un fichier Office qui gonflerait démesurément une fois ouvert : refusé avant d'être lu.

    Les tailles annoncées dans le .zip font foi : la lecture (zipfile) s'arrête à la taille annoncée de chaque entrée."""
    if extension not in OFFICE or not contenu.startswith(b"PK"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            entrees = archive.infolist()
    except (zipfile.BadZipFile, ValueError):
        return None  # pas lisible : l'erreur habituelle viendra à la lecture
    if len(entrees) > ENTREES_MAX or sum(e.file_size for e in entrees) > DECOMPRESSE_MAX:
        return ("Ce fichier deviendrait énorme une fois ouvert (plus de 1 Go) : il est peut-être piégé ou abîmé. "
                "Ouvrez-le dans son logiciel et enregistrez-le de nouveau.")
    return None


def diagnostic(contenu: bytes, extension: str) -> str | None:
    """Pourquoi un fichier ne se lit pas, quand on peut le dire d'après ses premiers octets, avec quoi faire."""
    if not contenu.strip():
        return "Ce fichier est vide : rien à convertir."
    office = {".docx": ("Word", "Word"), ".dotx": ("Word", "Word"), ".pptx": ("PowerPoint", "PowerPoint"),
              ".potx": ("PowerPoint", "PowerPoint"), ".xlsx": ("Excel", "Excel")}
    if extension in office:
        nom, app = office[extension]
        if contenu.startswith(b"PK"):
            return None
        if contenu.startswith(b"\xd0\xcf\x11\xe0"):  # conteneur OLE : fichier chiffré, ou ancien format .doc/.ppt/.xls
            return (f"Ce fichier {nom} est protégé par un mot de passe, ou enregistré dans l'ancien format Office "
                    f"(.doc, .ppt, .xls). Ouvrez-le dans {app}, retirez le mot de passe s'il y en a un, puis "
                    f"enregistrez-le en {extension}.")
        if contenu.startswith(b"%PDF"):
            return f"C'est en fait un PDF renommé en {extension} : renommez-le en .pdf et déposez-le de nouveau."
        return f"Ce n'est pas un vrai fichier {nom} (il a peut-être été renommé) : ouvrez-le dans {app} et enregistrez-le en {extension}."
    if extension == ".pdf":
        if not contenu.lstrip()[:1024].startswith(b"%PDF") and b"%PDF" not in contenu[:1024]:
            return "Ce n'est pas un vrai PDF (il a peut-être été renommé) : ouvrez-le et enregistrez-le en PDF."
        if b"/Encrypt" in contenu:
            return ("Ce PDF est protégé par un mot de passe : ouvrez-le, puis enregistrez-en une copie sans protection "
                    "(Imprimer → Enregistrer au format PDF).")
    return None


def _markdown_de(content: bytes, extension: str, stem: str) -> str:
    if extension == ".md":
        return decode_text(content)
    return convert_to_markdown(content, extension, stem)


def _en_markdown(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    texte = convert_to_markdown(content, extension, stem)
    if not texte.strip() or texte.strip() == f"# {stem}":
        raise ValueError(_aucun_texte(extension))
    return Resultat([(f"{stem}.md", texte.encode("utf-8"))], apercu=texte)


def _en_word(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    texte = _markdown_de(content, extension, stem)
    if not texte.strip():
        raise ValueError(_aucun_texte(extension))
    return Resultat([(f"{stem}.docx", markdown_to_docx(texte, stem))])


def _en_powerpoint(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    texte = _markdown_de(content, extension, stem)
    if not texte.strip():
        raise ValueError(_aucun_texte(extension))
    sortie, diapositives = markdown_to_pptx(texte, stem)
    return Resultat([(f"{stem}.pptx", sortie)],
                    [f"{diapositives} diapositive(s) : une couverture, puis une par titre du document ; les tableaux ont la leur."])


def _en_html(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    texte = _markdown_de(content, extension, stem)
    if not texte.strip():
        raise ValueError(_aucun_texte(extension))
    return Resultat([(f"{stem}.html", markdown_to_html(texte, stem))])


def verifier_modele(content: bytes, extension: str, options: dict[str, Any]) -> tuple[str, bytes]:
    nom_modele, modele = options_modele(options)
    for donnees, ext, quoi in ((content, extension, ""), (modele, "." + nom_modele.rsplit(".", 1)[-1].lower(), "Le modèle : ")):
        probleme = archive_suspecte(donnees, ext) or diagnostic(donnees, ext)
        if probleme:
            raise ValueError(quoi + (probleme[0].lower() + probleme[1:] if quoi else probleme))
    return nom_modele, modele


def _au_modele(appliquer: Callable[..., tuple[bytes, list[str], list[str]]],
               lister: Callable[[bytes, bytes, str], tuple[list, list, list]]) -> Callable[[bytes, str, str, dict[str, Any]], Resultat]:
    def convertir(content: bytes, extension: str, stem: str, options: dict[str, Any]) -> Resultat:
        nom_modele, modele = verifier_modele(content, extension, options)
        plan = None
        if options.get("sections"):  # le plan vérifié dans l'interface, sinon celui proposé
            plan = options.get("plan")
            if plan is None:
                plan = lister(content, modele, nom_modele)[2]
        sortie, rapport, avertissements = appliquer(content, modele, nom_modele, options.get("debut", 1), plan)
        # Pas d'aperçu ici : c'était 95 % du temps de conversion ; l'interface le demande à /api/apercu, sur clic
        return Resultat([(f"{stem} - mis au modèle{extension}", sortie)], rapport, avertissements)
    return convertir


APERCU_OFFICE = {".docx", ".pptx"}


def apercu_office(content: bytes, extension: str) -> str:
    """Le texte d'un Word ou d'un PowerPoint produit, en Markdown, pour l'aperçu (demandé à part : il est lent)."""
    if extension not in APERCU_OFFICE:
        raise ValueError("Pas d'aperçu pour ce type de fichier.")
    texte = convert_to_markdown(content, extension, "apercu")
    return re.sub(r"<!--.*?-->\n?", "", texte, flags=re.DOTALL)  # repères « Slide number » de la lecture PowerPoint


def _n(nombre: int, un: str, plusieurs: str) -> str:
    return f"{nombre} {un if nombre == 1 else plusieurs}"


def _messages_mapline(pages: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Ce que chaque page draw.io a donné, et ce qui a été laissé de côté, en phrases simples."""
    rapport, avertissements = [], []
    for page in pages:
        prefixe = f"Page « {page['name']} » : " if page["name"] else ""
        if page.get("empty"):
            avertissements.append(f"{prefixe or 'Une page : '}{'aucune carte' if page.get('carte') else 'aucune forme'}, elle n'a pas été reprise.")
            continue
        parties = []
        if "flow" in page:
            parties.append(f"un Flow de {_n(page['flow']['cards'], 'carte', 'cartes')} et {_n(page['flow']['links'], 'flèche', 'flèches')}")
        if "map" in page:
            m = page["map"]
            logiciels = f" (dont {_n(m['systems'], 'logiciel', 'logiciels')})" if m.get("systems") else ""
            parties.append(f"une Carte d'expérience de {_n(m['personas'], 'persona', 'personas')}{logiciels}, {_n(m['steps'], 'étape', 'étapes')} "
                           f"et {_n(m['cards'], 'carte', 'cartes')}" + (f", reliées par {_n(m['links'], 'flèche', 'flèches')}" if m["links"] else ""))
        if "sitemap" in page:
            arbre = f"une Arborescence de {_n(page['sitemap']['screens'], 'écran', 'écrans')}"
            if page["sitemap"]["globals"]:
                arbre += f" (+ {_n(page['sitemap']['globals'], 'écran accessible', 'écrans accessibles')} partout)"
            parties.append(arbre)
        if page.get("raison"):
            parties[-1] += f" ({page['raison']})"
        rapport.append(f"{prefixe}{' et '.join(parties)}." if prefixe else f"{' et '.join(parties)[0].upper()}{' et '.join(parties)[1:]}.")
        if page["dangling"]:
            n = page["dangling"]
            avertissements.append(f"{prefixe}{_n(n, 'flèche n’était reliée', 'flèches n’étaient reliées')} à aucune forme à un bout : "
                                  f"{'elle n’a' if n == 1 else 'elles n’ont'} pas été reprise{'s' if n > 1 else ''}.")
        if page["skipped"]:
            liste = ", ".join(f"« {t} »" for t in page["skipped"][:5]) + ("…" if len(page["skipped"]) > 5 else "")
            quoi = "textes et formes hors de la grille" if "map" in page else "cadres sans carte"
            avertissements.append(f"{prefixe}{quoi}, laissés de côté : {liste}.")
        if page.get("notes"):
            rapport.append(f"{prefixe}{_n(page['notes'], 'texte libre (post-it, légende) repris en note', 'textes libres (post-it, légendes) repris en notes')}."
                           if prefixe else f"{_n(page['notes'], 'texte libre (post-it, légende) repris en note', 'textes libres (post-it, légendes) repris en notes')}.")
    return rapport, avertissements


def _en_mapline(content: bytes, extension: str, stem: str, options: dict[str, Any]) -> Resultat:
    donnees, pages = drawio_to_mapline(content, extension, stem, options["mode"], options["couleurs"])
    rapport, avertissements = _messages_mapline(pages)
    return Resultat([(f"{stem}.mapline", donnees)], rapport, avertissements)


def _en_drawio(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    if extension in (".mapline", ".missionmap"):
        donnees, rapport, ignores = mapline_to_drawio(content)
        return Resultat([(f"{stem}.drawio", donnees)], rapport, ignores)
    return Resultat([(f"{stem}.drawio", extract_drawio(content, extension))], ["Schéma draw.io extrait de l'image."])


def _texte(fichiers: list[tuple[str, bytes]]) -> str:
    return "\n\n".join((f"— {nom} —\n" if len(fichiers) > 1 else "") + donnees.decode("utf-8-sig") for nom, donnees in fichiers)


def _en_excel(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    donnees = csv_to_xlsx(content, stem) if extension == ".csv" else json_to_xlsx(content)
    return Resultat([(f"{stem}.xlsx", donnees)])


def _en_csv(content: bytes, extension: str, stem: str, options: dict[str, Any]) -> Resultat:
    separateur = SEPARATEURS[options["separateur"]]
    if extension == ".xlsx":
        fichiers = xlsx_to_csv(content, stem, separateur)
    elif extension == ".json":
        fichiers = json_to_csv(content, stem, separateur)
    else:
        fichiers = csv_to_csv(content, stem, separateur)
    rapport = [f"{len(fichiers)} feuilles : un fichier CSV par feuille."] if len(fichiers) > 1 else []
    return Resultat(fichiers, rapport, apercu=_texte(fichiers))


def _en_json(content: bytes, extension: str, stem: str, _: dict[str, Any]) -> Resultat:
    donnees = xlsx_to_json(content) if extension == ".xlsx" else csv_to_json(content)
    return Resultat([(f"{stem}.json", donnees)], apercu=donnees.decode("utf-8"))


def _image(format_: str, extension: str) -> Callable[[bytes, str, str, dict[str, Any]], Resultat]:
    def convertir(content: bytes, _ext: str, stem: str, options: dict[str, Any]) -> Resultat:
        largeur = None if options["largeur"] == "originale" else int(options["largeur"])
        return Resultat([(f"{stem}{extension}", convert_image(content, format_, largeur))])

    return convertir


_LARGEUR = Option("largeur", "Largeur maximale", "choix", "originale", (
    Choix("originale", "Taille d'origine"), Choix("1920", "1920 px"), Choix("1280", "1280 px"), Choix("800", "800 px"),
), "Réduit les grandes images (captures d'écran haute définition, photos).")

_SEPARATEUR = Option("separateur", "Séparateur", "choix", "point-virgule", (
    Choix("point-virgule", "Point-virgule (Excel en français)"), Choix("virgule", "Virgule"), Choix("tabulation", "Tabulation"),
))

_TABLEAUX = frozenset({".csv", ".xlsx", ".json"})

CIBLES: tuple[Cible, ...] = (
    Cible(
        "markdown", "Markdown", ".md", "Documents",
        "Texte structuré (titres, listes, tableaux, schémas Mermaid), le format que lisent les apps de la suite.",
        ("SpecGen", "DocAnalyser"), frozenset(MARKDOWN_SOURCES - {".md"}), _en_markdown,
    ),
    Cible(
        "mapline", "Projet Mapline", ".mapline", "Schémas",
        "Chaque page draw.io devient un Flow, une Arborescence ou une Carte d'expérience, à ouvrir dans Mapline (Ouvrir un projet…).",
        ("Mapline",), frozenset({".drawio", ".dio", ".xml", ".png", ".svg"}), _en_mapline,
        (
            Option("mode", "Chaque page devient", "choix", "auto", (
                Choix("auto", "selon la page (automatique)"), Choix("flow", "un Flow"), Choix("sitemap", "une Arborescence"), Choix("both", "un Flow et une Arborescence"),
                Choix("map", "une Carte d'expérience"),
            ), "Pour imposer un type, finissez le nom de la page par [flow], [arbo] ou [carte]."),
            Option("couleurs", "Reprendre les couleurs de draw.io", "case", True),
        ),
    ),
    Cible(
        "drawio", "Schéma draw.io", ".drawio", "Schémas",
        "Les cartes d'expérience, Flows et Arborescences d'un projet Mapline en pages draw.io, ou le schéma caché dans une image exportée de draw.io.",
        ("draw.io",), frozenset({".mapline", ".missionmap", ".png", ".svg"}), _en_drawio,
    ),
    Cible(
        "docx", "Document Word", ".docx", "Documents",
        "Un document Word mis en forme (titres, listes, tableaux), à partager ou à reprendre.",
        ("Word",), frozenset((MARKDOWN_SOURCES | {".md"}) - {".docx"}), _en_word,
    ),
    Cible(
        "pptx", "Présentation PowerPoint", ".pptx", "Documents",
        "Une diapositive par titre du document (16:9), avec ses paragraphes, listes et tableaux, à reprendre dans PowerPoint.",
        ("PowerPoint",), frozenset((MARKDOWN_SOURCES | {".md"}) - {".pptx"}), _en_powerpoint,
    ),
    Cible(
        "html", "Page HTML", ".html", "Documents",
        "Une page web autonome, lisible dans n'importe quel navigateur, avec les schémas Mermaid dessinés.",
        ("Navigateur",), frozenset((MARKDOWN_SOURCES | {".md"}) - {".html", ".htm"}), _en_html,
    ),
    Cible(
        "docx-modele", "Word mis au modèle", ".docx", "Modèles",
        "Le contenu du document dans les styles, polices, marges, en-têtes et pieds de page d'un modèle Word. "
        "Titres, listes, tableaux, images et notes suivent.",
        ("Word",), frozenset({".docx"}), _au_modele(appliquer_modele_word, sections_word),
        (
            Option("modele", "Modèle Word", "fichier", None, accepte=(".dotx", ".docx"),
                   aide=".dotx, ou un Word déjà à la charte."),
            Option("sections", "Ranger dans les sections du modèle", "case", False,
                   aide="Chaque partie va sous le titre du modèle qui lui ressemble ; vous vérifiez avant."),
            Option("debut", "Commencer à la page", "nombre", 1, masque_si="sections",
                   aide="Les pages d'avant (couverture, sommaire…) restent celles du modèle."),
        ),
        sections=sections_word,
    ),
    Cible(
        "pptx-modele", "PowerPoint mis au modèle", ".pptx", "Modèles",
        "Les diapositives dans le masque, les dispositions, le thème et la taille d'un modèle PowerPoint. "
        "Titres et textes vont dans les zones du modèle ; images, tableaux et notes suivent.",
        ("PowerPoint",), frozenset({".pptx"}), _au_modele(appliquer_modele_ppt, sections_ppt),
        (
            Option("modele", "Modèle PowerPoint", "fichier", None, accepte=(".potx", ".pptx"),
                   aide=".potx, ou un PowerPoint déjà à la charte."),
            Option("sections", "Ranger dans les sections du modèle", "case", False,
                   aide="Les diapositives vont dans la section PowerPoint qui leur ressemble ; vous vérifiez avant."),
            Option("debut", "Commencer à la diapositive", "nombre", 1, masque_si="sections",
                   aide="Les diapositives d'avant (couverture, sommaire…) restent celles du modèle."),
        ),
        sections=sections_ppt,
    ),
    Cible(
        "xlsx", "Classeur Excel", ".xlsx", "Tableaux",
        "Un classeur avec en-tête en gras et colonnes ajustées ; les nombres restent des nombres.",
        ("AuditErgo", "Excel"), frozenset({".csv", ".json"}), _en_excel,
    ),
    Cible(
        "csv", "CSV", ".csv", "Tableaux",
        "Texte tabulé en UTF-8, ouvert sans accents abîmés par Excel ; un fichier par feuille.",
        ("DocAnalyser", "Excel"), _TABLEAUX, _en_csv, (_SEPARATEUR,),
    ),
    Cible(
        "json", "JSON", ".json", "Tableaux",
        "Une liste d'objets (une ligne = un objet, une colonne = une clé), pour les outils et les scripts.",
        (), frozenset({".csv", ".xlsx"}), _en_json,
    ),
    Cible(
        "png", "Image PNG", ".png", "Images",
        "Sans perte, transparence gardée : le bon format pour les captures d'écran.",
        ("SpecGen",), frozenset(IMAGE_SOURCES - {".png"}), _image("png", ".png"), (_LARGEUR,),
    ),
    Cible(
        "jpeg", "Image JPEG", ".jpg", "Images",
        "Plus léger pour les photos ; la transparence est remplacée par du blanc.",
        ("Word", "PowerPoint"), frozenset(IMAGE_SOURCES - {".jpg", ".jpeg"}), _image("jpeg", ".jpg"), (_LARGEUR,),
    ),
    Cible(
        "webp", "Image WebP", ".webp", "Images",
        "Format web léger, transparence gardée.",
        ("Navigateur",), frozenset(IMAGE_SOURCES - {".webp"}), _image("webp", ".webp"), (_LARGEUR,),
    ),
)

PAR_ID = {c.id: c for c in CIBLES}


@dataclass(frozen=True)
class Destination:
    """Une app de la suite : ce qu'elle lit telle quelle, et vers quoi convertir le reste (par ordre de préférence)."""
    id: str
    nom: str
    description: str
    preferences: tuple[str, ...]
    tel_quel: frozenset[str]
    bouton: str = ""  # libellé du bouton, si le nom (utilisé dans « pour <nom> ») ne convient pas


DESTINATIONS: tuple[Destination, ...] = (
    Destination("specgen", "SpecGen", "Documents et schémas en Markdown ; les maquettes JSON et les captures restent telles quelles.",
                ("markdown", "png"), frozenset({".md", ".json", ".png", ".jpg", ".jpeg"})),
    Destination("mapline", "Mapline", "Schémas draw.io en projets Mapline : Flows, Arborescences ou cartes d'expérience.",
                ("mapline",), frozenset({".mapline", ".missionmap"})),
    Destination("docanalyser", "DocAnalyser", "Ce que DocAnalyser ne lit pas directement (schémas, Mapline, Excel, texte) passe en Markdown.",
                ("markdown",), frozenset({".pdf", ".docx", ".pptx", ".html", ".htm", ".md", ".csv", ".json"})),
    Destination("auditergo", "AuditErgo", "Tableaux CSV et JSON en classeur Excel, le format des fichiers d'audit.",
                ("xlsx",), frozenset({".xlsx"})),
    Destination("charte", "la charte", "Vos Word et PowerPoint remis dans le modèle de l'entreprise (.dotx, .potx…) : "
                "choisissez le modèle dans les options.",
                ("docx-modele", "pptx-modele"), frozenset(), bouton="Word et PowerPoint à la charte"),
)
TOUTES_LES_SOURCES = frozenset().union(*(c.sources for c in CIBLES))


# Ces cibles ne lisent un PNG ou un SVG que s'il contient un schéma draw.io
_VIA_DRAWIO = {"markdown", "mapline", "drawio", "docx", "pptx", "html"}


def cibles_pour(extension: str, content: bytes | None = None) -> list[Cible]:
    """Les conversions possibles pour un fichier ; avec son contenu, une image sans schéma draw.io n'a que les images."""
    cibles = [c for c in CIBLES if extension in c.sources]
    if content is not None and extension in (".png", ".svg") and not looks_like_drawio_image(content, extension):
        cibles = [c for c in cibles if c.id not in _VIA_DRAWIO]
    return cibles
