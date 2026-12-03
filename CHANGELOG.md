# Historique des versions

## [Non publié]

### Ajouté

- Convertisseur multiformat de la suite Studio Dock : déposez des fichiers, choisissez le format d'arrivée (avec les
  apps qui l'utilisent), téléchargez le résultat, un par un ou dans un .zip. Tout se fait sur le poste, sans IA.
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
- Page « Formats » : toutes les conversions, et ce qui sert à chaque app de la suite.
- Fiche de l'app pour le catalogue de Studio Dock (`catalogue/convertisseur.json`) et icône corail de la suite.
- Workflows GitHub : tests à chaque push, fabrication de l'exe, et release automatique à la fusion d'une PR qui
  change de version (`scripts/bump_version.py`).

### Sécurité

- Une page web ouverte dans le navigateur ne peut pas se servir du Convertisseur : seules l'adresse 127.0.0.1
  (ou localhost) et l'interface de l'app sont acceptées.

## [0.1.0]

- Première version, créée depuis le modèle d'app de la suite Studio Dock.
