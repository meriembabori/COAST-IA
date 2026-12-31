# COAST-IA Studio — mise à jour Vercel

Ce correctif reprend la version COAST_IA_Correctif_Vercel (backend FastAPI avec Redis).
Il ne nécessite pas une nouvelle application Vercel ni un nouveau projet Google Cloud.

## Fichiers à copier dans le projet existant
- dist/index.html
- dist/studio-pro.css
- dist/studio-pro.js
- backend/main.py
- backend/admin.py
- tests/test_admin_isolated.py (facultatif)
- INSTALLATION_STUDIO.md

Effectuer une copie de sauvegarde du projet avant de remplacer les fichiers.
Ne supprimer aucun dossier existant : dist/assets, dist/data, dist/maps, backend/data,
les modules Python, main.py, pyproject.toml, vercel.json et les dépendances restent nécessaires.
Ne jamais placer le fichier JSON de clé GEE dans le dossier du dépôt.

Les images et le logo déjà intégrés au projet sont réutilisés.
Le mode sombre est le nouveau défaut pour une première visite ; le choix clair/sombre
déjà enregistré par un utilisateur demeure prioritaire.

## Activer l'administration
Dans Vercel > ton projet actuel > Settings > Environment Variables, ajouter :
COAST_ADMIN_CODE = un nouveau code complexe distinct du COAST_ACCESS_CODE (24 caractères min).
Garder ce code privé. Ne jamais le mettre dans GitHub ou dans le fichier HTML.
Pour générer un code aléatoire dans PowerShell :
    python -c "import secrets; print(secrets.token_urlsafe(32))"

Garder EE_PROJECT, GEE_SERVICE_ACCOUNT_JSON, COAST_ONLINE, COAST_VERCEL,
COAST_ACCESS_CODE et les variables Redis déjà configurés.
L'accès normal à la démonstration continue à utiliser le code existant : l'espace
Administration demande EN PLUS le code administrateur. Aucun compte utilisateur
individuel n'est créé. La supervision affiche GEE, Redis, état de maintenance,
et activité du verrou Redis ; aucune donnée d'authentification n'est restituée.
Le bouton de maintenance bloque uniquement les nouvelles requêtes Landsat/Sentinel-2
et les nouveaux chargements d'indices. Les archives accessibles et les calculs déjà
lancés restent disponibles. La maintenance persiste dans Redis jusqu'à réactivation.
En local, elle n'est conservée qu'en mémoire. Le code admin vit seulement en mémoire
du navigateur pendant l'ouverture de la fenêtre. Les actions sont contrôlées côté serveur.

## Mettre à jour le dépôt
Depuis VS Code, à la racine du dépôt existant :
    git status
    git add dist/index.html dist/studio-pro.css dist/studio-pro.js backend/main.py backend/admin.py tests/test_admin_isolated.py INSTALLATION_STUDIO.md
    git commit -m "COAST-IA Studio : thèmes et administration"
    git push origin main

Ne pas utiliser git add . si une clé ou un fichier .env se trouve dans le dossier.
Le dépôt doit rester privé car les échantillons RF restent côté serveur.
Après mise à jour de la variable d'environnement, si nécessaire redéployer dans Vercel.

## Démarrage local
    python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
Ouvrir http://127.0.0.1:8000.
Pour tester l’administration en local, définir $env:COAST_ADMIN_CODE avant de lancer
le serveur. Les calculs GEE nécessitent les identifiants locaux valides.

## Recette
Les données et algorithmes scientifiques d'origine sont conservés. Le diagramme circulaire
calcule uniquement les proportions d'érosion et d'accrétion parmi les transitions,
pas une proportion de surface stable. Aucune valeur fictive, aucun taux de tendance
non calculé, et pas de vue 3D simulée. Les résultats sont toujours distingués
entre archives et calculs cloud.
Tests réalisés : syntaxe JS/Python et 3 tests isolés FastAPI avec GEE/Redis simulés.
Le rendu navigateur n'a pas pu être vérifié ici (Chromium indisponible).
GEE et Redis réels ainsi que les limites Vercel doivent être vérifiés sur le site.
Tester les deux thèmes, tous les onglets, les calculs NDVI/NDWI/MNDWI, RF, Sentinel-2,
les exports, le polygone, le bouton Solutions et le mode maintenance.
