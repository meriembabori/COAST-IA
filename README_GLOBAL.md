# COAST-IA Global — Guide du projet
Meriem Babori et Ilham Arhal • Master Géomatique appliquée aux géosciences et à l’environnement • FSBM

Nouvelle interface mondiale (racine du site), ancienne application Saïdia préservée dans /classic.html.
Les statistiques initiales sont les données archivées du projet V3, jamais des calculs simulés pour une nouvelle zone.

## Démarrage local (Windows, terminal PowerShell de VS Code)
Décompressez l'archive, ouvrez son dossier COAST_IA_Global dans VS Code. Python 3.12 est recommandé (version déclarée pour Vercel).
```powershell
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:EE_PROJECT = "project-id-508217"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```
Ouvrir http://127.0.0.1:8000. Pour tester Earth Engine avec votre compte local, exécuter `earthengine authenticate` une fois, puis relancer le serveur. Pour utiliser un compte de service local, définir GOOGLE_APPLICATION_CREDENTIALS avec le chemin réel de sa clé et COAST_ONLINE=1.
Le stockage local SQLite est distinct de la base Redis de Vercel. Avant de lancer le serveur en local, choisir un premier compte administrateur avec COAST_ADMIN_EMAIL et COAST_ADMIN_PASSWORD (secret fort de 12 caractères minimum, ne jamais enregistrer dans Git). Ces variables initialisent le compte à sa première connexion ; elles ne réinitialisent pas un compte déjà enregistré.

## Déploiement Vercel existant
1. Conserver une sauvegarde et travailler d'abord sur une nouvelle branche Git. Copier le contenu de ce dossier dans votre dépôt, à sa racine, en conservant vos paramètres serveur et vos données.
2. Vérifier que main.py, pyproject.toml, backend/ et dist/ sont au même niveau.
3. Les paramètres du projet existant restent FastAPI, Root Directory ./.
4. Garder les variables de production EE_PROJECT=project-id-508217, COAST_ONLINE=1, COAST_VERCEL=1, GEE_SERVICE_ACCOUNT_JSON (JSON complet, secret), KV_REST_API_URL et KV_REST_API_TOKEN (intégration Upstash). Pas de code d'accès commun nécessaire.
5. Ne jamais envoyer la clé JSON, le token Redis, le mot de passe ou .venv sur GitHub.
6. Vérifier les autorisations du compte de service Earth Engine : calcul et création des cartes, plus utilisation du service. Le projet doit être enregistré et l'API activée. Tester avec un compte SIGiste. Éviter les rôles Cloud trop larges.
7. Pousser la branche sur GitHub, tester la prévisualisation (les variables GEE de Preview doivent être configurées séparément si nécessaire), puis fusionner vers main après validation.
8. Ouvrir l'URL de production en navigation privée : tableau de bord consultable, calcul exigeant un compte et les droits nécessaires. Aucun compte Google personnel requis pour le visiteur ou le SIGiste connecté via COAST-IA.

Compte administrateur de production : garder le compte existant dans Redis. Pour le créer/réinitialiser avec le backend, utiliser `python -m backend.manage_admin` depuis le terminal ; saisir les informations Upstash en privé, puis le compte et son mot de passe. Le script ne met pas les secrets dans le code. Ne pas partager le mot de passe d'administration avec les visiteurs.

## Parcours de démonstration
- Visiteur : archives Saïdia 2000–2026, carte satellite/OSM, navigation 2D, vue terrain 3D et globe, thème clair/sombre, catalogue publié, création de compte.
- Utilisateur : accès à ses projets, résultats publiés. L'inscription n'attribue jamais de privilèges.
- SIGiste : l'administrateur attribue le rôle ; rechercher une ville, dessiner un polygone, choisir un indice et une date, lancer un calcul, exporter les résultats, importer des couches GeoJSON et soumettre un projet.
- Expert : valider/rejeter un projet soumis ; l'administrateur publie les résultats approuvés.
- Administrateur : utilisateurs, rôles standard et rôles personnalisés (permissions non administratives), projets des utilisateurs, couches de projet, audit, maintenance. L'administration est côté serveur, pas seulement une page cachée.

## Traitements
* Landsat C2 L2 (5/7/8/9) et Sentinel-2 SR : masques nuage, réflectance, médiane saisonnière, dix indices et RGB.
* Sentinel-1 GRD : composite médian VV.
* Transitions eau/terre apparentes : NDWI/MNDWI et seuil configurable, ou RF/SVM/CART avec points d'apprentissage fournis pour la zone. Validation indépendante fournie par le SIGiste. K-means à 4 groupes, sans attribution automatique des classes.
* Relief : Copernicus DEM GLO30 (MNS), pentes, exposition, ombrage, profil des points de ligne ; ETOPO1 à résolution régionale pour bathymétrie.
* Risques : seuil d'altitude et indicateur pondéré altitude/pente, non assimilables à un modèle d'inondation ou à une analyse AHP complète.
* Exports : CSV, JSON, GeoJSON, impression/PDF du rapport, GeoTIFF direct à taille limitée. Les archives conservent les exports originaux.
* Tuiles GEE de calculs privés : temporaires (30 min). Les statistiques des projets restent en base ; les cartes calculées ne sont pas archivées intégralement.

## Limites, coûts et vérification
- Calcul spatial borné à 10 000 km² d'emprise, 3° par côté, latitudes ±80°, 12 millions de pixels, 200 sommets ; pas de traitement trans-antiméridien. Rechercher partout dans le monde, puis traiter une zone raisonnable. L'absence de scènes ou de pixels valides produit une erreur explicite. Pas de valeurs fabriquées.
- Vercel exécute la requête de calcul de manière synchrone ; limites de durée, mémoire et quotas GEE/Redis. Les tâches durables et une file distribuée restent à mettre en place pour les analyses massives.
- MapLibre (CDN), cartes et relief externes demandent Internet et WebGL ; les services cartographiques ont leurs propres conditions. L'image du bandeau est illustrative, non une image scientifique de résultat. Les statistiques Saïdia ne sont pas transférées à une autre zone.
- Les données métier sont dans Redis côté production ou SQLite côté local. Une base PostgreSQL/PostGIS, stockage objet des rasters et sauvegardes automatisées sont une évolution, pas une migration réalisée.
- Non inclus en version scientifique complète : transects automatiques mondiaux et DSAS (module historique conservé), modèle hydrodynamique, vraie AHP multi-critères, prévisions IA et alertes automatiques, bâtiments 3D, validation géodésique terrain, import direct Shapefile/GeoPackage, MFA, récupération par e-mail et vérification d'identité. Le profil échantillonne les sommets fournis. Aucun service payant imposé.
- Tests locaux : `python -m pip install -r requirements-dev.txt`, puis `python -m unittest discover -s tests`. Tests de calcul avec mock : autorisations, projet, publication, validation géométrique. Les appels réels GEE, les tuiles distantes, Redis, l'affichage WebGL et le déploiement de production nécessitent une recette en environnement connecté. Aucune garantie de fonctionnement à 100 % sans cette recette.
