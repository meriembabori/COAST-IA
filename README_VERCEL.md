# COAST-IA – adaptation Vercel Hobby

Copier le contenu du correctif à la racine du dépôt COAST-IA déjà préparé pour Render.
Les fichiers `dist/`, `backend/data/`, scripts de calcul, tests et dépendances d'origine restent nécessaires.
La maquette et les données scientifiques restent celles du projet. Ne publier aucun fichier de clé JSON sur GitHub.
Le dépôt doit être privé, car les échantillons RF sont dans backend/data.
Ne pas stocker de secrets dans les fichiers du projet.

## Configuration Vercel
- Projet : coast-ia ; preset FastAPI ; Root Directory : ./
- Build/Output Settings : valeurs par défaut
- Variables :
  - EE_PROJECT = project-id-508217
  - COAST_ONLINE = 1
  - COAST_VERCEL = 1
  - COAST_ACCESS_CODE : ne sert plus, le site est public.
  - GEE_SERVICE_ACCOUNT_JSON = contenu complet de la clé JSON du compte de service (secret Vercel)
- Ne pas utiliser GOOGLE_APPLICATION_CREDENTIALS=/etc/secrets/... : ce chemin était propre à Render.
- Déployer d'abord puis connecter l'intégration Upstash Redis (plan gratuit) dans Storage. Si l'offre gratuite n'est pas disponible, ne pas poursuivre vers un plan payant. Env vars UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN (ou KV_REST_API_URL + KV_REST_API_TOKEN) sont nécessaires. Redéployer après ajout.
- Ouvrir https://URL-DU-SITE/api/status sans identifiants. Vérifier ready: true.
- Ouvrir ensuite la racine du site avec le même navigateur.

## Limites / tests
Vercel fonctionne par requête : les calculs sont exécutés pendant la requête initiale, résultats enregistrés côté serveur dans Redis et lus ensuite. Un verrou partagé empêche deux calculs simultanés. Les résultats expirent après une heure. Les tuiles expirent après 30 minutes. Les objets Sentinel-2 sont reconstruits à partir de la méthode et de la fenêtre d'origine lors des affichages ; les cartes restent des calculs GEE, pas des valeurs inventées. Leur restitution et leurs performances sont à vérifier.
Les fichiers publics de maquette sont servis par CDN ; les API de calcul sont publiques mais plafonnées par des limites globales de requêtes et un verrou Redis. Les échantillons RF demeurent côté serveur.
La limite Hobby de 300 secondes par requête peut empêcher les traitements GEE lourds ; la limite de taille de réponse s'applique aux gros exports. Aucune garantie de fonctionnement à 100 % : si ces limites sont atteintes, revenir à un hébergement de serveur persistant (ou adapter davantage le calcul par tâches). Le débit gratuit de Redis est aussi limité.
Test effectué : compilation Python et assertions JS du module Solutions. Pas de déploiement Vercel, pas de connexion GEE/Redis réelle ni recette d'intégration effectués. Tester NDWI/NDVI/MNDWI, RF, ROI, Sentinel-2, transects, validation, cartes et exports.
