# Règles pour Claude

App de la suite Studio Dock, créée depuis le modèle d'app. Guide complet : document « Faire une app de la suite
Studio Dock » ; design system : Night Navy.

## Versions et releases

- **Ne jamais changer la version sans l'accord de la personne responsable de l'app.** Avant de lancer
  `scripts/bump_version.py` (ou de modifier `VERSION`), lui demander si les changements doivent faire une release,
  et lesquels, en lui proposant le numéro (correctif → patch, nouveauté → minor). Sans réponse : pas de changement.
- Les PR de travail ne touchent pas à `VERSION` : elles ajoutent leur ligne au CHANGELOG, section « Non publié ».
- Une release = une PR « Version X.Y.Z » qui ne fait que `python scripts/bump_version.py X.Y.Z`. Sa fusion sur `main`
  publie tout seul le tag, la release et l'exe (workflow `.github/workflows/release.yml`).
- Ne jamais créer de tag ni de release à la main : le workflow s'en charge.

## Code

- Garder le contrat de Studio Dock : `backend/launcher.py` et `/health` ne se modifient pas ; les tests de
  `tests/test_contrat.py` doivent toujours passer. Port réservé : **8150**.
- Pas d'IA : toutes les conversions sont déterministes (le résultat ne dépend que du fichier, et du modèle choisi
  pour Word et PowerPoint mis au modèle).
- Une conversion = une `Cible` dans `backend/conversions/__init__.py` (formats de départ, options, fonction) et ses
  tests. L'interface lit le catalogue sur `/api/conversions` : rien à changer côté React pour une nouvelle cible.
- Conversions reprises d'autres dépôts : `vers_markdown.py`, `drawio_markdown.py`, `mapline_markdown.py` viennent de
  SpecGen (aminart/SpecGenerator) ; `drawio_mapline.py` est le portage de `scripts/drawio-to-mapline.mjs` de Mapline (la lecture des cartes
  d'expérience, `drawio_carte.py`, et le choix du type de chaque page, `drawio_type.py`, sont propres à ConvertHub).
  Une correction faite ici est à reporter là-bas (et inversement), en gardant les mêmes règles et messages.
- Sécurité : `backend/securite.py` (hôte local, même origine, en-têtes) ; tests avec
  `TestClient(app, base_url="http://127.0.0.1")`. Voir SECURITY.md.
- Deux langues : tout texte affiché existe en français et en anglais (interface : `t()` + `frontend/src/en.json` ;
  serveur : `backend/traduction.py`). `tests/test_traduction.py` le vérifie.
- Interface : classes et jetons Night Navy, en-tête `nn-appbar`, titre `nn-page-head`. Seule l'icône a sa couleur.

## PR

- Une PR par sujet, directement vers `main`, jamais empilée sur une autre.
- Tests : `python -m pytest`, et `cd frontend && npm run build`.
