# Sécurité

Le Convertisseur est un serveur local : il n'écoute que sur `127.0.0.1` et sert son interface au navigateur du
poste. « Local » ne veut pas dire « à l'abri » : n'importe quel site ouvert dans le navigateur peut envoyer des
requêtes à `127.0.0.1`. Les protections ci-dessous sont dans `backend/securite.py` et `backend/main.py`, et vérifiées
par `tests/test_api.py`.

| Risque | Protection |
| --- | --- |
| Un site fait pointer son nom de domaine vers 127.0.0.1 pour lire les réponses (« DNS rebinding ») | Seuls les hôtes `127.0.0.1`, `localhost` et `::1` sont acceptés (403 sinon). |
| Une page piégée envoie des fichiers à convertir ou fait fabriquer une archive (« CSRF ») | Les requêtes POST ne sont acceptées que depuis l'interface de l'app (même origine) ou sans navigateur. Pas de CORS. |
| Une page tierce affiche l'app dans un cadre ou lit ses fichiers | En-têtes `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `Cross-Origin-Resource-Policy: same-origin`, `nosniff`. |
| Nom de fichier piégé (`../`, caractères interdits) | Les noms produits sont recalculés côté serveur ; dans l'archive .zip, seul le nom de base est gardé (pas de « zip slip »). |
| Fichier énorme | 200 Mo maximum par fichier. |
| XML piégé (schéma draw.io) | Lu avec la bibliothèque standard de Python, qui ne charge ni entités externes ni fichiers. |
| Texte injecté dans les documents produits | Échappé en HTML (page HTML, étiquettes draw.io) ; écrit par python-docx dans Word ; jamais interprété dans l'interface (React échappe, pas de `dangerouslySetInnerHTML`). |
| Fichiers gardés sur le poste | Rien n'est enregistré : les fichiers sont convertis en mémoire et rendus au navigateur. Le journal ne contient pas leur contenu. |

La page HTML produite charge Mermaid depuis cdn.jsdelivr.net pour dessiner les schémas quand elle est ouverte avec
une connexion ; sans connexion, le code des schémas reste lisible.

## À la charge de l'équipe

- **Qui peut écrire dans le dossier partagé de Studio Dock peut exécuter du code sur tous les postes** (exe). Limiter
  l'écriture aux personnes qui préparent les versions.
- **Exe non signé** : Windows affiche l'alerte SmartScreen. Une signature de code de l'entreprise prouverait l'origine.

## Signaler un problème

Par un « Security advisory » privé sur GitHub (onglet *Security › Report a vulnerability*), pas par une issue publique.
