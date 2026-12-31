# COAST-IA — accueil cartographique public
Correctif à appliquer à la version **Studio avec comptes et rôles** déjà déployée.

## 1. Mettre à jour le projet
Décompresser ce ZIP puis copier les dossiers backend, dist et tests dans le dossier racine du projet Git COAST-IA (celui qui contient déjà main.py, pyproject.toml et vercel.json). Accepter le remplacement des fichiers existants. Ne pas effacer les autres fichiers ni les archives.

Le fichier index.html contient directement le thème et le script de l'interface ; studio-pro.css et studio-pro.js en sont les sources de maintenance. Aucune nouvelle variable Vercel, aucun nouvel abonnement et aucune réinstallation de Redis ne sont nécessaires. Ne jamais copier les clés JSON de compte de service, les fichiers .env ou les mots de passe dans GitHub.

Dans le terminal PowerShell de VS Code, à la racine du dépôt :
```powershell
git add backend/main.py backend/online.py dist/index.html dist/studio-pro.css dist/studio-pro.js tests
git commit -m "Accueil cartographique public et authentification des calculs"
git push origin main
```
Dans Vercel > Deployments, attendre Ready, puis ouvrir Visit sur le dernier déploiement Production. Ctrl+0 remet le zoom du navigateur à 100 % ; Ctrl+F5 recharge la page.

## 2. Vérifier l'application
- En navigation privée, la racine affiche le véritable tableau de bord, sans authentification obligatoire. Les archives Landsat existantes, transitions, secteurs, transects et exports archivés sont consultables. Les indices non archivés nécessitent un calcul GEE.
- Le bouton soleil/lune alterne sombre et clair et mémorise le choix.
- Un clic sur un nouveau calcul ouvre une fenêtre Se connecter / Créer un compte sans quitter la carte.
- Un nouveau compte est Utilisateur. Il consulte les archives ; l'administrateur peut attribuer le rôle SIGiste. Les comptes SIGiste et Administrateur peuvent effectuer les calculs si le moteur GEE est connecté.
- Le compte Administrateur conserve le module Administration et les réglages existants.
- Les nouveaux calculs, couches GEE et résultats privés sont protégés par le serveur. Aucun changement n'est apporté aux algorithmes scientifiques ni aux résultats des archives.
- Si Vercel affiche son propre écran d'authentification, vérifier Deployment Protection et l'URL de Production. Ne pas confondre cette protection avec les comptes COAST-IA.
- Les tests locaux utilisent des simulations d'Earth Engine : ils ne valident pas les quotas, les droits IAM ou les calculs réels sur Vercel. Testez NDVI, NDWI, MNDWI et Sentinel-2 en production avec le compte SIGiste ou Administrateur.
