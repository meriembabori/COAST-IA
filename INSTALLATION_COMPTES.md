# COAST-IA — version avec comptes et rôles

## A. Mettre à jour le projet déjà publié

1. Faire une copie de sauvegarde du projet actuel.
2. Décompresser ce ZIP. Copier son contenu à la racine du dépôt existant COAST-IA (COAST_IA_Render), et accepter le remplacement des fichiers indiqués. Il est compatible avec le dernier correctif Vercel, même si le correctif Studio n'a pas été installé. Les autres fichiers, images, données, dépendances et algorithmes restent indispensables.
3. Ne jamais copier de clé de service JSON dans le dépôt. Le dépôt demeure privé (échantillons RF).
4. Ce paquet contient une .gitignore basée sur la version Vercel. Si votre fichier local contient des exclusions supplémentaires, les conserver.

## B. Créer le premier administrateur (Vercel)

Dans Settings > Environment Variables du projet COAST-IA, ajouter ces deux variables côté serveur :
- COAST_ADMIN_EMAIL : votre adresse e-mail, que vous choisirez.
- COAST_ADMIN_PASSWORD : votre propre mot de passe fort, 12 à 128 caractères, unique et privé.
- COAST_ADMIN_NAME : facultatif, nom affiché (défaut : Administrateur COAST-IA).

Utiliser la valeur complète, en mode secret pour le mot de passe. Ne jamais envoyer le mot de passe dans la conversation ou l'ajouter à GitHub.

Laisser en place les variables EE_PROJECT, GEE_SERVICE_ACCOUNT_JSON, COAST_ONLINE, COAST_VERCEL et Redis (KV_REST_API_URL, KV_REST_API_TOKEN ou UPSTASH équivalents).
Les anciennes variables COAST_ACCESS_CODE et COAST_ADMIN_CODE ne sont plus utilisées. Elles peuvent être supprimées du tableau Vercel une fois la nouvelle version publiée, si aucun ancien déploiement n'en dépend.

Le premier administrateur est créé lors de sa première connexion réussie avec l'adresse et le mot de passe définis. Ne pas inscrire cette adresse via le formulaire public. Une fois le compte créé, vous pouvez supprimer COAST_ADMIN_PASSWORD de Vercel après avoir vérifié la connexion : le mot de passe est conservé uniquement sous forme hachée dans Redis. Garder COAST_ADMIN_EMAIL pour protéger le compte initial. Une modification ultérieure du mot de passe se fait dans Mon compte, pas dans les variables d'environnement.

Redis doit rester connecté ; les comptes sont persistants, sans expiration, séparés des résultats temporaires. L'éviction automatique doit rester désactivée pour les comptes. Le démarrage local stocke les comptes dans .coast-accounts.sqlite3 (exclu de Git).

## C. Envoyer le correctif sur GitHub

Depuis le terminal VS Code, dans le dossier du projet :

    git status
    git add .gitignore backend/accounts.py backend/online.py backend/admin.py backend/main.py dist/accueil.html dist/accounts.css dist/accounts.js dist/index.html dist/studio-pro.css dist/studio-pro.js tests/test_accounts.py INSTALLATION_COMPTES.md
    git commit -m "COAST-IA : comptes individuels et roles"
    git push origin main

Attendre le déploiement Vercel (ou redéployer si besoin). Utiliser le lien de production. Si une protection propre à Vercel (Deployment Protection / Vercel Authentication) existe, cette protection est distincte de COAST-IA : vérifier que le domaine de production est accessible au public. Le code de démonstration HTTP Basic a été supprimé du backend COAST-IA.

## D. Les espaces
- Visiteur : accueil public, présentation, création de compte, connexion. Aucun compte obligatoire pour lire l'accueil.
- Utilisateur : inscription personnelle ; accès au WebSIG, filtres, cartes et archives, mesures locales et exports d'archives. Pas de nouveau calcul GEE.
- SIGiste : accès aux fonctions Utilisateur et aux calculs GEE (Landsat, Sentinel-2, indices spectraux et zone personnalisée). L'administrateur attribue ce rôle après inscription. Les identifiants des résultats sont associés à leur auteur ; un autre SIGiste ne peut pas lire un résultat privé. Les comptes sont persistants, les résultats cloud restent temporaires (TTL existant d'une heure). Exporter les résultats importants.
- Administrateur : toutes les fonctions SIGiste, gestion des comptes, attribution des rôles, suspension/réactivation, supervision du moteur et maintenance. Le compte initial ne peut pas être suspendu ou rétrogradé par l'interface.
- Tous les comptes : Mon compte permet de modifier son propre mot de passe et de se déconnecter.

La page de connexion est intégrée à l'interface et s'ouvre seulement sur demande. Aucune fenêtre HTTP Basic n'est nécessaire. Pas de compte Google Earth Engine individuel pour les SIGistes : le backend conserve son compte de service.

## E. Tests
Exécuter uniquement le nouveau test d'intégration des comptes :
    python -m unittest discover -s tests -p test_accounts.py
Les anciens tests d'accès anonyme/Basic du projet sont obsolètes avec le nouveau contrôle des rôles.
Tests réalisés : visiteurs/permissions, création de comptes, connexion et déconnexion, contrôle des rôles, changement de mot de passe, stockage Redis simulé et propriété des résultats ; syntaxe JS/Python. Aucun compte réel utilisé.
Le navigateur, Redis réel, GEE réel et le déploiement Vercel restent à tester.
L'inscription ne vérifie pas encore l'adresse par e-mail ; récupération de mot de passe par e-mail et MFA non implémentés. Ne pas considérer cette version académique comme une solution d'authentification de production auditée. Le volume gratuit et les quotas GEE/Redis restent limités.
