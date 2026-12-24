# Historique des versions

## [Non publié]

### Ajouté

- draw.io → Carte d'expérience : les couloirs verticaux (personas en colonnes, étapes qui descendent) sont lus comme
  les couloirs horizontaux, et reconnus en mode automatique.
- Un couloir qui nomme un logiciel ou un système (« Agenda en ligne », « CRM », « Application mobile »…) devient un
  persona logiciel, dessiné en carré arrondi dans Mapline. L'aperçu le signale, le compte rendu les compte, et le
  sens inverse (Mapline → draw.io) le garde.

## [0.5.0] — 2026-12-14

### Amélioré

- draw.io → Mapline : une carte dessinée en plusieurs morceaux (rectangle, texte posé dessus, pastilles « #étiquette »)
  ne perd plus son texte : elle redevient une seule carte avec son texte et ses étiquettes (avant, seule la pastille
  restait). Dans un Flow, une dernière ligne « #mot » devient aussi des étiquettes.
- draw.io → Mapline plus fidèle : les post-it, bulles et textes libres deviennent des notes de cartes (ou le texte
  au-dessus du Flow) au lieu d'être jetés ; le titre des couloirs et cadres devient une étiquette des cartes ; les
  couleurs `light-dark(…)` des schémas récents, la police, la taille et le gras du texte sont gardés ; les calques et
  formes masqués ne sont plus repris ; une flèche vers un groupe ou vers une autre flèche n'est plus perdue (ni ne
  donne de carte vide) ; les variables `%nom%` sont remplacées et l'infobulle devient une note ; dans une
  Arborescence, un écran atteint par deux chemins garde le second (« aussi depuis »).

## [0.4.0] — 2026-12-11

### Sécurité

- Un Word, PowerPoint ou Excel piégé de quelques Mo pouvait gonfler à plusieurs Go une fois ouvert (« bombe de
  décompression ») et saturer la mémoire du poste pendant la mise au modèle : il est maintenant refusé avant d'être lu
  (plus de 1 Go une fois décompressé), document comme modèle. Même garde pour les pages draw.io compressées (50 Mo).
- Les parties de Word lues directement par l'app (notes de bas de page) ne développent plus aucune entité XML, quelle
  que soit la version installée de lxml.
- La nouvelle route du rangement par sections refuse, comme les autres, les requêtes venues d'un autre site ; un test
  vérifie désormais que toute route qui modifie est protégée.
- Interface : mermaid mis à jour (11.17), qui corrige une faille d'injection de script dans certains schémas.

### Ajouté

- Convertir vers une présentation PowerPoint (`.pptx`) : un Word, un PDF, une page HTML ou un Markdown devient une
  présentation 16:9, avec une couverture, une diapositive par titre, les tableaux sur la leur, et la suite d'une
  diapositive trop pleine sur la suivante.
- L'app en anglais : bouton FR / EN dans l'en-tête (au départ, la langue du navigateur), choix retenu sur le poste.
  Interface, noms des conversions et options, messages d'erreur et comptes rendus sont traduits ; les fichiers
  produits restent tels quels.

- Word et PowerPoint mis au modèle (famille « Modèles ») : déposez des documents Word ou des présentations, choisissez
  un modèle (`.dotx`/`.docx` ou `.potx`/`.pptx`) dans les options, et leur contenu est remis dans les styles, en-têtes,
  masques, dispositions et thème du modèle. Titres, listes, tableaux, images, notes suivent ; ce qui ne peut pas
  suivre (graphiques, SmartArt…) est signalé. La mise en forme posée
  à la main est retirée : le modèle décide (gras, italique et souligné restent).
- Option « Le document commence à la page » (ou « à la diapositive ») : les premières pages du modèle (couverture,
  sommaire…) sont gardées et le document vient ensuite.
- Les options d'une conversion peuvent demander un second fichier (le modèle), envoyé avec chaque conversion.
- Option « Ranger dans les sections du modèle » : chaque partie du document va dans la section du modèle qui lui
  ressemble (titres Word et leur texte d'exemple, sections PowerPoint). Un tableau par fichier montre le rangement
  et permet de le corriger avant la conversion ; une partie sans section est laissée de côté, une section vide garde
  son texte d'exemple.
- Mise au modèle des documents écrits sans styles : en Word, les lignes courtes en gras ou plus grandes deviennent
  les titres du modèle (niveau d'après « 1. », « 1.2 » ou la taille), les puces et numéros tapés à la main deviennent
  ses listes ; en PowerPoint, un titre écrit dans une simple zone de texte en haut va dans la zone de titre. Ces
  titres servent aussi au rangement par sections.
- Bibliothèque de modèles de l'équipe : les modèles Word et PowerPoint rangés dans le dossier `Modeles` du dossier
  partagé de Studio Dock (sous-dossiers = groupes) se choisissent dans une liste, sans les importer. Un modèle pris
  là est relu à chaque ouverture : le remplacer dans le partage suffit pour que tout le monde ait la nouvelle version.
- Les corrections du rangement par sections sont retenues pour chaque modèle : la fois suivante, une partie au titre
  semblable va d'office là où vous l'aviez mise (« Oublier mes corrections » pour revenir à la proposition).
- Le modèle choisi est retenu sur le poste (dans le navigateur) d'une visite à l'autre ; bouton « Oublier ».

### Modifié

- Aperçu d'un PowerPoint : sans les repères « Slide number » qui s'affichaient entre les diapositives.
- Mettre au modèle : un sélecteur Word / PowerPoint en étape 1 montre un seul modèle à la fois (retenu d'une visite à
  l'autre ; il bascule tout seul si l'on ne dépose que des documents de l'autre type). Pendant la conversion, une
  roue de chargement tourne dans le bouton ; les fichiers produits s'affichent juste dessous, prêts à télécharger.
- La page Convertir se lit en trois étapes numérotées : 1. Pour quoi faire ? (« Pour une app » ou « Vers un
  format », avec les formats rangés par famille), 2. Vos fichiers (rappel de l'app ou du format choisi),
  3. Convertir.
- Après un changement d'app ou de réglages, une seule bannière signale les résultats précédents, qui restent
  téléchargeables mais repliés (« Voir le détail »).
- Le bilan distingue les fichiers « pas utiles pour cette app » et les « formats non pris en charge ».
- Choix de l'app au clavier : un seul arrêt de tabulation, flèches pour changer.
- Page Formats : « Que faire de mon fichier ? » (« J'ai un fichier… » → ce qu'on peut en obtenir et pour quelle app),
  et des noms de formats lisibles (« Word », « Image PNG ») au lieu des extensions.
- Messages d'échec plus précis, avec quoi faire : fichier vide, renommé, protégé par mot de passe, ancien format
  Office, PDF scanné sans texte.
- Au-delà de 5 fichiers : filtre Tous / Échecs / À convertir / Convertis / Non convertis, pastilles du bilan
  cliquables.
- « Tout retirer » et la croix d'un fichier se rattrapent : « Annuler » pendant 10 secondes.
- Sans fichier ni format choisi, la liste des formats invite à choisir au lieu d'afficher le premier.
- Écran vide : un encart « Comment ça marche » en trois étapes ; sur écran tactile, « Ajoutez vos fichiers » au lieu
  de « Glissez ».
- Deux sections : « Convertir » et « Mettre au modèle » (nouvel onglet). La mise au modèle n'est plus une app de
  destination : on choisit ses modèles Word et PowerPoint en étape 1, puis on dépose les documents.
- Beaucoup moins de texte : descriptions des apps et des formats en info-bulle, aides des options raccourcies,
  « Comment ça marche » en trois lignes, compte rendu de chaque fichier replié (« Voir le détail », avec le nombre de
  remarques), page Formats sans les cartes par destination ni la colonne « Résultat », page À propos retirée.
- Pendant la conversion : le fichier en cours (« En cours : … ») au-dessus de la barre, annoncé aux lecteurs
  d'écran.
- Mise au modèle environ 8 fois plus rapide : l'aperçu du Word ou du PowerPoint produit n'est plus calculé à chaque
  conversion (95 % du temps), mais seulement quand on clique sur « Voir l'aperçu ».
- Une conversion longue ne bloque plus l'app : le serveur la fait à part et continue de répondre pendant ce temps.

## [0.3.0] — 2026-12-07

### Ajouté

- Un type de document par onglet draw.io : le nouveau choix « selon la page (automatique) », proposé par défaut,
  reconnaît chaque page (couloirs ou rangées « Phases », « Étapes », « Objectif » → Carte d'expérience ; traits sans
  pointe ou arbre tracé de haut en bas → Arborescence ; le reste → Flow) et le compte rendu dit pourquoi.
- Le type d'une page peut aussi être imposé en finissant son nom par `[carte]`, `[flow]`, `[arbo]` ou `[flow+arbo]` :
  il passe avant le choix fait pour tout le fichier, et le crochet est retiré du nom de l'onglet Mapline.

### Modifié

- Mapline → draw.io : chaque page porte son type entre crochets (« Parcours [flow] »), pour que le schéma revienne
  avec les mêmes onglets, du même type.

## [0.2.0] — 2026-12-07

### Ajouté

- Cartes d'expérience : une page draw.io dessinée en carte (couloirs ou titres des personas à gauche, phases et
  étapes en haut, cartes dans la grille) devient une Carte d'expérience Mapline, avec ses alternatives, points de
  décision, étiquettes, couleurs et flèches. Choix « une Carte d'expérience » de l'option « Chaque page devient ».
- Le sens inverse : les cartes d'expérience d'un projet Mapline deviennent des pages draw.io, qui se reconvertissent
  sans perte de structure.
- Aperçu des cartes d'expérience en tableau (phases, étapes, une ligne par persona).

### Modifié

- L'app s'appelle maintenant ConvertHub : `ConvertHub.exe`, identifiant `converthub` dans Studio Dock (fiche
  `catalogue/converthub.json`). Le port reste 8150. Les réglages retenus par l'ancienne version ne sont pas repris.

## [0.1.0] — 2026-12-03

### Ajouté

- Convertisseur multiformat de la suite Studio Dock : déposez des fichiers, choisissez l'app où les
  utiliser ou le format d'arrivée, téléchargez le résultat, un par un ou dans un .zip. Tout se fait sur le poste,
  sans IA.
- Schémas draw.io (.drawio, .xml, .drawio.png, .drawio.svg) en projets Mapline : chaque page devient un Flow, une
  Arborescence ou les deux, couleurs comprises, avec le compte rendu de ce qui a été laissé de côté. Mêmes règles
  que le script `drawio-to-mapline` de Mapline.
- Projets Mapline en schémas draw.io (Flows et Arborescences), et schéma draw.io extrait d'une image exportée de
  draw.io.
- Documents en Markdown, repris de SpecGen (Word, PDF, PowerPoint, Excel, HTML, texte, draw.io, Mapline), avec en
  plus les CSV et les Arborescences Mapline.
- Markdown (et tout document lisible en Markdown) en document Word ou en page HTML autonome, schémas Mermaid
  compris.
- Tableaux : CSV, Excel et JSON dans tous les sens (séparateur au choix, UTF-8 lisible par Excel).
- Images : PNG, JPEG et WebP, avec réduction de la largeur.
- « Pour quelle app ? » : on choisit l'app de destination, chaque fichier reçoit automatiquement sa conversion (ou
  reste tel quel s'il y est déjà lisible), un lot mélangé se convertit en un clic ; le .zip contient tout ce qu'il
  faut pour l'app. « Autre format » et le choix par fichier restent possibles.
- Mise en page en deux colonnes sur grand écran, barre d'action en bas sur téléphone, progression (« 2/5 ») et bilan
  (convertis, échecs, déjà prêts).
- Messages lisibles : ce que chaque conversion a donné, avertissements mis en avant, erreurs expliquées avec le
  détail technique replié.
- Aperçus : Markdown rendu avec ses schémas Mermaid, Flows et Arborescences Mapline et pages draw.io dessinés, CSV et
  JSON en tableau.
- Changer une option ne fait plus disparaître les résultats : ils restent téléchargeables, marqués « à refaire ».
- Les réglages (app, format, options) sont retenus d'une fois sur l'autre.
- Page « Formats » : toutes les conversions, et ce qui sert à chaque app de la suite.
- Fiche de l'app pour le catalogue de Studio Dock (`catalogue/convertisseur.json`) et icône rose de la suite.
- Workflows GitHub : tests à chaque push, fabrication de l'exe, et release automatique à la fusion d'une PR qui
  change de version (`scripts/bump_version.py`).

### Sécurité

- Une page web ouverte dans le navigateur ne peut pas se servir du Convertisseur : seules l'adresse 127.0.0.1
  (ou localhost) et l'interface de l'app sont acceptées.
