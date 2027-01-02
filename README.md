# COAST-IA — Déploiement Web (Render + GitHub privé)

La maquette originale est dans `dist/` et le serveur FastAPI dans `backend/`.
Le moteur Earth Engine utilise les données et méthodes existantes. Le projet
Cloud est `project-id-508217`. Aucun mot de passe ni clé Google n'est livré.

## 1. GitHub
Créer un nouveau dépôt **privé** (par exemple COAST-IA), puis pousser le
contenu de ce dossier (pas le ZIP lui-même). Les échantillons d'apprentissage
sont privés ; ne pas publier le dépôt. Ne jamais ajouter de clé GEE au dépôt,
même privé. Le frontend seul, sur GitHub Pages, ne peut pas exécuter FastAPI.

## 2. Google Cloud
Dans https://console.cloud.google.com/iam-admin/serviceaccounts?project=project-id-508217,
créer un compte de service dédié à cette application (pas Owner/Editor).
Le projet doit déjà être enregistré pour l'usage Earth Engine et l'API
Earth Engine activée. Accorder uniquement les rôles nécessaires au projet,
notamment Earth Engine Resource Viewer et Service Usage Consumer, selon
les permissions requises. Vérifier l'accès réel avec le backend.
Créer une clé JSON du compte de service uniquement si la politique du projet
l'autorise. Conserver le fichier sur votre ordinateur ; ne pas le transmettre
par email, dans le chat, dans le frontend, ni sur GitHub.
Documentation : https://developers.google.com/earth-engine/guides/service_account

## 3. Render
Ouvrir https://dashboard.render.com/ et connecter le dépôt GitHub privé.
Créer un **Web Service**, runtime Docker, plan **Free**.
Le Dockerfile héberge l'interface et l'API sur une seule URL HTTPS.
Dans Environment, ajouter :
- EE_PROJECT = project-id-508217
- COAST_ONLINE = 1
- COAST_ACCESS_CODE = un code secret choisi, au moins 16 caractères
- GOOGLE_APPLICATION_CREDENTIALS = /etc/secrets/gee-service-account.json

Dans Secret Files, créer le fichier `gee-service-account.json` en y mettant
la clé JSON du compte de service (uniquement dans Render, jamais dans Git).
Si le service a déjà démarré, redéployer après configuration.
Health Check Path : /api/health.
Le blueprint render.yaml décrit également ces paramètres ; la clé JSON
reste à ajouter dans le tableau de bord Render.

## 4. Recette réelle
Ouvrir l'URL HTTPS attribuée par Render. Authentification de démonstration :
utilisateur `coast`, mot de passe = COAST_ACCESS_CODE. Le professeur n'a
besoin ni de compte GEE ni de Python. Cette restriction protège vos quotas.
Vérifier /api/status (ready: true), et tester :
- basemaps satellite/OSM, mode clair/sombre ;
- Landsat RF, NDWI et MNDWI ; indices NDVI/NDWI/MNDWI ;
- ROI dessiné, secteurs, validation, transects, solutions ;
- Sentinel-2 2022–2026, cartes de transition, exports.
Les erreurs GEE et limites de mémoire peuvent persister. Les archives ne
sont pas des recalculs. Le test local ne prouve pas l'accès GEE depuis Render.

Render Free peut se mettre en veille après 15 min et redémarrer en environ
une minute. Ses limites de ressources et de trafic peuvent affecter les
calculs. Ne pas passer à une offre payante ni renseigner de carte si vous
souhaitez rester sur une offre gratuite. Le projet GEE doit rester éligible
à son accès non commercial et à ses quotas.
