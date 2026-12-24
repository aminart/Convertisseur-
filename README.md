# ConvertHub

App de la suite Studio Dock qui met n'importe quel document au format qu'attendent les autres apps : SpecGen,
Mapline, DocAnalyser, AuditErgo… Tout se fait sur le poste, **sans IA ni connexion** : le résultat ne dépend que du
fichier.

Deux sections. **Convertir**, en trois étapes : 1. **Pour une app** (SpecGen, Mapline, DocAnalyser, AuditErgo) :
chaque fichier déposé reçoit la conversion qui lui convient, ou reste tel quel s'il y est déjà lisible ; ou bien
**vers un format**, choisi soi-même. 2. Déposez les fichiers (un lot mélangé se convertit en un clic ; chaque fichier
peut recevoir une autre conversion). 3. Convertissez. Téléchargez ensuite les fichiers un par un, ou tout ce qu'il faut pour l'app dans un `.zip`. Les
résultats s'affichent en aperçu (Markdown rendu avec ses schémas Mermaid, Flows et Arborescences dessinés, tableaux),
et l'app retient vos réglages d'une fois sur l'autre (dans le navigateur de ce poste). **Mettre au modèle** : choisissez
vos modèles Word et PowerPoint (retenus eux aussi), déposez les documents, récupérez-les remis dans le modèle.

L'app est en **français et en anglais** : la langue du navigateur au premier lancement (français, sinon anglais),
puis le bouton FR / EN de l'en-tête, retenu sur ce poste.

Pour ajouter une app de destination : une `Destination` dans `backend/conversions/__init__.py` (conversions
préférées, extensions déjà lisibles telles quelles).

## Conversions

| Vers | Depuis | Pour |
| --- | --- | --- |
| **Markdown** `.md` | Word, PDF, PowerPoint, Excel, CSV, HTML, texte, schémas draw.io, projets Mapline | SpecGen, DocAnalyser |
| **Projet Mapline** `.mapline` | Schémas draw.io (`.drawio`, `.dio`, `.xml`, `.drawio.png`, `.drawio.svg`) | Mapline |
| **Schéma draw.io** `.drawio` | Projets Mapline (cartes d'expérience, Flows, Arborescences) ; images exportées de draw.io avec le schéma | draw.io |
| **Document Word** `.docx` | Markdown et tout ce qui se convertit en Markdown | Word |
| **Présentation PowerPoint** `.pptx` | Word, PDF, HTML, Markdown et tout ce qui se convertit en Markdown : couverture, une diapositive par titre `#` ou `##` (et à chaque `---`), un tableau par diapositive, la suite d'une diapositive trop pleine sur la suivante (16:9) | PowerPoint |
| **Page HTML** `.html` | Markdown et tout ce qui se convertit en Markdown (schémas Mermaid dessinés) | Navigateur |
| **Word mis au modèle** `.docx` | Word, avec un modèle `.dotx` ou `.docx` | Word |
| **PowerPoint mis au modèle** `.pptx` | PowerPoint, avec un modèle `.potx` ou `.pptx` | PowerPoint |
| **Classeur Excel** `.xlsx` | CSV, JSON | AuditErgo, Excel |
| **CSV** `.csv` | Excel (un fichier par feuille), JSON, CSV (changer de séparateur) | DocAnalyser, Excel |
| **JSON** `.json` | CSV, Excel | Outils, scripts |
| **Images** `.png` `.jpg` `.webp` | PNG, JPEG, WebP, BMP, GIF, TIFF | SpecGen (captures), Word… |

Le détail est dans l'app, page **Formats**.

### draw.io → Mapline

Portage du script `scripts/drawio-to-mapline.mjs` de Mapline, avec les mêmes règles et le même compte rendu :

- **Flow** : chaque forme devient une carte placée sur la grille à peu près comme dans draw.io ; losange → Choix ;
  ellipse, « Terminator » ou forme très arrondie → Début ou Fin selon ses flèches ; le reste → Activité. Les flèches
  gardent texte, pointillé, couleur et côté de départ ou d'arrivée.
- **Arborescence** : chaque ligne va de l'écran parent à l'écran enfant ; les formes sans ligne deviennent des écrans
  globaux ; tous les écrans sont « À créer ». Un écran atteint par deux lignes reste sous la première et garde
  l'autre chemin (« aussi depuis »).
- Ajouts de ConvertHub au script de Mapline :
  - **cartes en plusieurs morceaux** (rectangle, texte posé dessus, pastilles « #étiquette ») : recomposées en une
    seule carte, texte puis étiquettes ; une dernière ligne « #mot » donne les étiquettes, dans un Flow aussi ;
  - **textes libres, post-it et bulles** : en note de la carte (ou de l'écran) qu'ils touchent presque, sinon dans le
    texte au-dessus du Flow (le brouillon de l'Arborescence) ; l'infobulle d'une forme devient aussi sa note ;
  - **couloirs et cadres titrés** d'un Flow : leur titre devient une étiquette de chacune de leurs cartes ;
  - flèche accrochée à un **groupe** sans titre : reliée à la forme du groupe la plus proche de l'autre bout ; flèche
    accrochée à **une autre flèche** (embranchement) : reliée à la forme d'où part, ou où arrive, cette flèche ;
  - **couleurs `light-dark(…)`** des schémas qui suivent le thème clair ou sombre : la couleur claire ; **police**
    (avec empattement, à chasse fixe, manuscrite), **taille** du texte et **gras** posé dans le texte gardés avec
    les couleurs ;
  - **calques et formes masqués**, contenu des groupes repliés : laissés de côté, comme dans draw.io ;
  - **variables** (`%nom%`, formes avec « placeholders ») remplacées par leur valeur.
- Laissés de côté et signalés : cadres titrés sans carte, flèches sans forme à un bout, images.

En plus du script de Mapline (`backend/conversions/drawio_carte.py`), une page peut devenir une **Carte
d'expérience**, lue comme une grille :

- les **personas** sont les lignes : couloirs draw.io (« swimlane »), grandes bandes horizontales qui contiennent des
  cartes, ou à défaut les titres posés dans la colonne de gauche (première ligne : le nom, la suite : le rôle) ;
- des **couloirs verticaux** (personas en colonnes, étapes qui descendent) se lisent de la même façon, la page tournée
  d'un quart de tour : les titres de gauche donnent alors les phases et les étapes ;
- un couloir qui nomme un **logiciel** ou un système (« Agenda en ligne », « Logiciel de caisse », « CRM »,
  « Application mobile »…) donne un persona logiciel, dessiné en carré arrondi dans Mapline ;
- au-dessus, la dernière rangée de titres donne les **étapes**, celle d'avant les **phases** (chaque étape va sous la
  phase au-dessus d'elle), le reste l'**objectif**. Des titres de ligne « Objectif : … », « Phases », « Étapes »
  fixent le rôle de leur rangée ;
- les **cartes** d'une case (persona × étape) : côte à côte, elles ouvrent des colonnes dans l'étape ; l'une sous
  l'autre, ce sont des alternatives ; un losange est un point de décision ; une dernière ligne « #mot #mot » donne
  les étiquettes. Les flèches entre cartes deviennent les liens.

Chaque page d'un fichier draw.io devient son propre onglet Mapline (`backend/conversions/drawio_type.py`). Avec
« selon la page (automatique) », le choix par défaut, le type est reconnu page par page : couloirs (horizontaux ou verticaux) ou rangées
« Phases », « Étapes », « Objectif : … » → Carte d'expérience ; traits sans pointe, ou arbre tracé de haut en bas sans
losange ni forme de début ou de fin → Arborescence ; sinon Flow. Un nom de page qui finit par `[carte]`, `[flow]`,
`[arbo]` ou `[flow+arbo]` impose son type, quel que soit le choix fait pour le fichier ; le crochet est retiré du nom
de l'onglet. Une carte dessinée sans couloirs ni titres de rangée a besoin de `[carte]`.

Le sens inverse (Mapline → draw.io) dessine chaque carte d'expérience, Flow et Arborescence sur une page draw.io
nommée avec son type entre crochets,
dans cette disposition ; le schéma obtenu se reconvertit en `.mapline` sans perte de structure. Le storyboard, les
lignes de texte, les notes et les lignes de séparation d'une carte n'ont pas d'équivalent dans draw.io : ils sont
signalés.

### Word et PowerPoint mis au modèle

Section « Mettre au modèle » : on choisit les modèles une fois (étape 1), et ils servent pour tous les documents
déposés. Sans IA : le résultat ne
dépend que du document et du modèle.

- **Word** (`backend/conversions/modele_word.py`) : le résultat part du modèle (styles, polices, couleurs, marges,
  en-têtes et pieds de page) ; son texte d'exemple est remplacé par le contenu du document. Un style que le modèle
  connaît (même nom : « Titre 1 », « Liste à puces »…) prend son apparence ; un style propre au document prend celle du
  style dont il dérive. Images, liens, listes, tableaux et notes de bas de page suivent ; graphiques, SmartArt, objets
  incorporés et commentaires sont signalés.
- **PowerPoint** (`backend/conversions/modele_ppt.py`) : le résultat part du modèle (masque, dispositions, thème, taille
  de diapositive) ; ses diapositives d'exemple sont retirées. Chaque diapositive prend la disposition du même nom, sinon
  celle qui a les mêmes zones (titre, sous-titre, contenu, image). Titres et textes vont dans les zones du modèle ;
  images, tableaux, formes libres et notes suivent, à l'échelle sans déformation si la taille change.
- **Documents écrits sans styles** (`backend/conversions/structure_word.py`, `_titre_devine` dans `modele_ppt.py`) :
  - Word, si le document n'a aucun vrai titre : une ligne courte en gras ou plus grande que le texte devient un titre
    du modèle (niveau donné par sa numérotation « 1. », « 1.2 », sinon par sa taille). Un document tout en gras est
    laissé tel quel.
  - Word : les lignes qui commencent par « - », « • », « – »… deviennent la liste à puces du modèle, et deux lignes
    ou plus de suite en « 1. », « 2) », « a) » sa liste numérotée (marqueur tapé retiré).
  - PowerPoint : sans zone de titre remplie, la zone de texte courte du haut de la diapositive, écrite au moins aussi
    grand que le reste, va dans la zone de titre du modèle.
- **À partir de quelle page** : l'option « Commencer à la page » (« à la diapositive » pour PowerPoint)
  garde les premières pages du modèle (couverture, sommaire, mentions…) et place le document après. Un fichier Word
  ne contient pas ses pages : on suit les marques que Word enregistre là où chaque page commençait au dernier
  affichage, ou à défaut les sauts de page et de section du modèle. Un saut de page est ajouté si besoin pour que le
  document commence sur une nouvelle page.
- **Ranger dans les sections du modèle** (`backend/conversions/sections.py`) : pour un modèle déjà découpé.
  - En Word, les sections sont les titres du modèle et leur texte d'exemple ; en PowerPoint, ses sections.
  - Chaque partie du document (un titre et ce qui suit, ou une section PowerPoint, ou une diapositive) va dans la
    section dont le titre lui ressemble le plus (mêmes mots, sans numéros, accents ni petits mots). Les sous-parties
    suivent leur partie.
  - Avant la conversion, un tableau montre ce rangement par fichier ; on peut le corriger (une section, « Avec la
    partie au-dessus » ou « Laisser de côté »).
  - Ces corrections sont retenues sur le poste pour chaque modèle (par son nom de fichier, `frontend/src/memoire.ts`) :
    la fois suivante, une partie au titre semblable va d'office là où on l'avait mise. « Oublier mes corrections »
    revient à la proposition de l'app.
  - Une partie qui ne va nulle part est laissée de côté. Une section sans partie garde le texte d'exemple du
    modèle. Le compte rendu cite les unes et les autres.
- **Mise en forme manuelle** : polices, tailles, couleurs et espacements posés à la main sont retirés : le modèle
  décide. Le gras, l'italique et le souligné restent.

#### Bibliothèque de modèles de l'équipe

Plutôt que d'importer les modèles sur chaque poste, on les range une fois dans le dossier partagé de Studio Dock
(celui des mises à jour, par exemple sur le disque Q:), dans un sous-dossier `Modeles` :

```
Q:\StudioDock-partage\
  catalogue.json, StudioDock\, SpecGen\…      (Studio Dock)
  Modeles\
    Charte générale.dotx
    Direction\Rapport de projet.dotx
    Marketing\Présentation client.potx
```

- Dans « Mettre au modèle », chaque modèle (Word, PowerPoint) propose « Ou prendre un modèle de l'équipe… », rangé
  par sous-dossier (deux niveaux au plus). Les `.dotx`/`.docx` vont au modèle Word, les `.potx`/`.pptx` au
  PowerPoint. L'import d'un fichier reste possible.
- Un modèle pris dans la bibliothèque est relu à chaque ouverture de l'app : remplacer le fichier dans le dossier
  partagé suffit pour que tout le monde ait la nouvelle version. Si le partage n'est pas connecté, la dernière copie
  gardée sur le poste sert.
- Le dossier est trouvé tout seul : ConvertHub lit le dossier partagé dans les réglages de Studio Dock
  (`%LOCALAPPDATA%\StudioDock\config.json`, ou `studiodock.config.json` préparé par l'administratrice). Pour un
  autre dossier : variable d'environnement `CONVERTHUB_MODELES`.
- Lecture seule : l'app n'écrit jamais dans ce dossier et n'en lit que des modèles (`backend/bibliotheque.py`).

### Documents → Markdown

Repris de SpecGen (`backend/markdown_converter.py`) : MarkItDown pour Word, PDF, PowerPoint et HTML (sans sa
détection de type par IA, qui alourdirait l'exe), openpyxl pour Excel, conversion maison des schémas draw.io (graphe
Mermaid + liste des relations) et des projets Mapline. Ajouts : CSV et Arborescences Mapline.

## Langues (français, anglais)

Le français est la langue de référence ; l'anglais s'ajoute à deux endroits :

- **Interface** : chaque texte passe par `t("texte français")` (ou `tn(n, "singulier", "pluriel")`) de
  `frontend/src/i18n.ts`, et sa traduction va dans `frontend/src/en.json` (le texte français est la clé, `{nom}` une
  variable).
- **Serveur** : l'interface envoie sa langue (`Accept-Language`) ; `backend/traduction.py` traduit à la sortie le
  catalogue, les erreurs, les comptes rendus et les titres de parties. Les conversions écrivent toujours en français
  (certaines sont partagées avec SpecGen et Mapline) : un texte fixe va dans `TEXTES`, un message avec des nombres ou
  des noms dans `MOTIFS`. Les noms cités entre « » (pages, styles, sections) ne sont pas traduits, ni le contenu des
  fichiers produits.

`tests/test_traduction.py` vérifie que tout le catalogue et toute l'interface sont traduits, et que des conversions
réelles en anglais ne laissent pas de français. Un texte ajouté sans sa traduction fait échouer les tests.

## Lancer et développer

Prérequis : Python 3.11 ou plus, Node.js 20 ou plus.

```
pip install -r requirements-dev.txt
cd frontend && npm install && cd ..
start_dev.bat
```

`start_dev.bat` lance le serveur Python et l'interface sur http://localhost:5173. Sur Mac ou Linux :
`python backend/launcher.py --no-browser` dans un terminal, `cd frontend && npm run dev` dans un autre.

- **Ajouter une conversion** : une `Cible` dans `backend/conversions/__init__.py` (formats de départ, options,
  fonction), et ses tests. L'interface lit le catalogue sur `/api/conversions` : rien à changer côté React.
- **Tests** : `python -m pytest` (dont le contrat de Studio Dock et la sécurité), `cd frontend && npm run build`.

## Contrat de Studio Dock

```
ConvertHub.exe [--port 8150] [--no-browser] [--version]
GET /health -> {"status": "ok", "app": "converthub", "name": "ConvertHub", "version": "x.y.z"}
```

Port réservé : **8150**. Port imposé déjà pris par une autre application : l'app s'arrête avec le code 2.

## Ajouter l'app à Studio Dock

1. Dans Studio Dock, **Préparer pour l'équipe › Applications**, ajoutez l'app avec la fiche de
   `catalogue/converthub.json` (type « S'ouvre dans le navigateur », port 8150, icône `icone/app.svg`), ou
   copiez cette entrée dans `catalogue.json` du dossier de l'équipe et `icone/app.svg` dans `icons/converthub.svg`.
2. Déposez l'exe de la release dans le sous-dossier `apps/converthub/` du dossier de l'équipe.

## Fabriquer l'exe et publier

`build_exe.bat` (Windows) ou `build_exe_mac.sh` fabrique l'exe dans `dist/`. La recette `app.spec` embarque les
bibliothèques de lecture des documents et laisse de côté Magika, onnxruntime, pandas et numpy.

Publier : notez les changements dans `CHANGELOG.md` (« Non publié »), puis une PR « Version X.Y.Z » avec
`python scripts/bump_version.py X.Y.Z`. Sa fusion sur `main` crée le tag, la release et l'exe Windows
(workflow **Release**). Ne créez pas le tag ni la release à la main.

## Contenu du dépôt

| Fichier | Rôle |
|---|---|
| `backend/app_info.py` | Identité de l'app (id, nom, programme, port). |
| `backend/launcher.py` | Point d'entrée de l'exe : contrat de Studio Dock. |
| `backend/main.py` | Serveur : `/health`, `/api/conversions`, `/api/analyser`, `/api/sections`, `/api/convertir`, `/api/apercu`, `/api/archive`, `/api/bibliotheque`, interface. |
| `backend/securite.py` | Protection de l'API locale (voir SECURITY.md). |
| `backend/traduction.py` | Version anglaise de ce que renvoie le serveur. |
| `backend/bibliotheque.py` | Bibliothèque de modèles de l'équipe (dossier partagé de Studio Dock), en lecture seule. |
| `backend/conversions/` | Le catalogue et les conversions. |
| `frontend/` | Interface React + Tailwind avec Night Navy (textes anglais : `src/en.json`). |
| `catalogue/converthub.json` | Fiche de l'app pour le catalogue de Studio Dock. |
| `icone/` | Icône de l'app (SVG, petite version, `.ico`, `.icns`). |
| `app.spec`, `build_exe.bat`, `build_exe_mac.sh` | Fabrication de l'exe. |
| `.github/workflows/` | Tests à chaque push ; release et exe à la fusion d'une nouvelle version. |
