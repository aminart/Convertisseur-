# Sécurité

ConvertHub est un serveur local : il n'écoute que sur `127.0.0.1` et sert son interface au navigateur du
poste. « Local » ne veut pas dire « à l'abri » : n'importe quel site ouvert dans le navigateur peut envoyer des
requêtes à `127.0.0.1`. Les protections ci-dessous sont dans `backend/securite.py` et `backend/main.py`, et vérifiées
par `tests/test_api.py` et `tests/test_securite.py`.

| Risque | Protection |
| --- | --- |
| Un site fait pointer son nom de domaine vers 127.0.0.1 pour lire les réponses (« DNS rebinding ») | Seuls les hôtes `127.0.0.1`, `localhost` et `::1` sont acceptés (403 sinon). |
| Une page piégée envoie des fichiers à convertir ou fait fabriquer une archive (« CSRF ») | Les requêtes POST (analyser, sections, convertir, archive) ne sont acceptées que depuis l'interface de l'app (même origine) ou sans navigateur. Pas de CORS. Un test vérifie que toute nouvelle route POST est couverte. |
| Une page tierce affiche l'app dans un cadre ou lit ses fichiers | En-têtes `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `Cross-Origin-Resource-Policy: same-origin`, `nosniff`. |
| Nom de fichier piégé (`../`, caractères interdits) | Les noms produits sont recalculés côté serveur ; dans l'archive .zip, seul le nom de base est gardé (pas de « zip slip »). |
| Fichier énorme | 200 Mo maximum par fichier (document comme modèle). |
| « Bombe de décompression » : un Word, PowerPoint ou Excel de quelques Mo qui gonfle à plusieurs Go une fois ouvert et sature la mémoire du poste | Refusé avant toute lecture au-delà de 1 Go décompressé ou 20 000 éléments (document et modèle). Une page draw.io compressée est limitée à 50 Mo. Les images (Pillow) et la lecture par MarkItDown ont leurs propres plafonds. |
| XML piégé (schéma draw.io, parties d'un Word) : entités qui se multiplient (« billion laughs ») ou qui lisent un fichier du poste (« XXE ») | draw.io : bibliothèque standard de Python, qui ne charge ni entités externes ni fichiers. Parties Word lues par l'app : lxml sans entités, sans DTD, sans réseau. python-docx, python-pptx et openpyxl (avec defusedxml) font de même. |
| Bibliothèque de modèles (dossier partagé) : une page demande un fichier hors du dossier (`../`, chemin absolu, lien symbolique) | Lecture seule. Seuls les `.dotx`, `.docx`, `.potx`, `.pptx` du dossier (deux sous-dossiers au plus) sont servis ; le chemin est vérifié après résolution des liens, sinon 404. Le contenu n'est lisible que par l'interface (hôte local, pas de CORS). |
| Rangement par sections modifié à la main (paramètre `plan`) | Vérifié élément par élément : une section existante, « avec la partie au-dessus » ou rien ; sinon refusé. |
| Texte injecté dans les documents produits | Échappé en HTML (page HTML, étiquettes draw.io) ; écrit par python-docx dans Word ; jamais interprété dans l'interface (React échappe, pas de `dangerouslySetInnerHTML`). |
| Fichiers gardés sur le poste | Les fichiers sont convertis en mémoire et rendus au navigateur ; le journal ne contient pas leur contenu. Seuls restent, dans le navigateur de ce poste : les modèles Word et PowerPoint choisis (bouton « Oublier » pour les retirer), les réglages, la langue et les corrections du rangement par sections (titres des parties et des sections). Rien ne part ailleurs. |
| Dépendances | `pip-audit` (Python) : aucune faille connue. `npm audit` : mermaid mis à jour (11.17) ; reste une alerte faible sur KaTeX, inclus par mermaid, sans effet ici (les schémas des aperçus sont affichés comme des images, qui n'exécutent pas de script). |

La page HTML produite charge Mermaid depuis cdn.jsdelivr.net pour dessiner les schémas quand elle est ouverte avec
une connexion ; sans connexion, le code des schémas reste lisible.

## À la charge de l'équipe

- **Un fichier piégé reste un risque de blocage** : un PDF très mal formé peut encore ralentir ou faire échouer la
  conversion (la lecture des PDF n'a pas de plafond propre). Au pire, relancer l'app ; rien n'est exécuté.

- **Qui peut écrire dans le dossier partagé de Studio Dock peut exécuter du code sur tous les postes** (exe). Limiter
  l'écriture aux personnes qui préparent les versions.
- **Qui peut écrire dans `Modeles` du dossier partagé choisit les modèles de toute l'équipe.** Un modèle piégé est
  traité comme n'importe quel fichier (plafonds, XML sans entités), mais limiter l'écriture aux personnes qui tiennent
  la charte.
- **Exe non signé** : Windows affiche l'alerte SmartScreen. Une signature de code de l'entreprise prouverait l'origine.

## Signaler un problème

Par un « Security advisory » privé sur GitHub (onglet *Security › Report a vulnerability*), pas par une issue publique.
