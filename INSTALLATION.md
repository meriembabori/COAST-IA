# COAST-IA — Ocean Studio
Mise à jour graphique à appliquer après la version **Accueil WebSIG avec comptes et rôles**.

1. Décompresser le ZIP.
2. Copier le dossier `dist` à la racine du projet COAST-IA existant, accepter le remplacement des trois fichiers. Ne pas supprimer les autres fichiers.
3. Ouvrir PowerShell dans VS Code à la racine du dépôt puis exécuter :

```powershell
git add dist/index.html dist/studio-pro.css dist/studio-pro.js
git commit -m "COAST-IA Ocean Studio - design clair et sombre"
git push origin main
```

4. Dans Vercel, attendre le statut Ready du nouveau déploiement, puis ouvrir le site. Ctrl+0 pour zoom 100 %, Ctrl+F5 pour recharge complète.
5. Le visiteur ouvre le tableau de bord, sans connexion obligatoire. Le mode clair est le choix par défaut pour un nouveau navigateur, et le bouton lune/soleil conserve le choix. Les anciens navigateurs gardent leur préférence.
6. Pour un nouveau calcul GEE, se connecter ou créer un compte. Le rôle SIGiste est attribué par l'administrateur. Les données existantes, les droits et le backend ne sont pas modifiés.

La barre informative est masquée. La couverture commune (quatrième indicateur réel), l'opacité, les couches, le polygone de zone d'analyse et les mesures locales restent disponibles. Le panneau Paramètres défile indépendamment sur écran large, avec le bouton de calcul accessible en permanence. Les graphiques présentent les données archivées, sans courbes décoratives inventées. Les paysages d'illustration existants sont intégrés à la page ; la carte reste la véritable carte interactive.

Aucune nouvelle variable Vercel. Les 14 tests backend hors ligne et la syntaxe des scripts HTML ont été vérifiés. Le rendu visuel final et les calculs GEE en production restent à contrôler sur Vercel.
