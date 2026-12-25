# Archiveo : un seul fichier, tout est automatique

**Double-cliquez sur `ARCHIVEO_TOUT_AUTOMATIQUE.bat`.** Il fait tout, de A à Z, et écrit un **journal complet**.

## Ce qu'il fait

| Étape | Détail |
|---|---|
| Prérequis | installe Python, Git, GitHub CLI et Inno Setup s'ils manquent (winget, gratuit) |
| Compte GitHub | vous connecte (un code s'affiche : Entrée, collez-le dans la page qui s'ouvre, autorisez). Pas de compte ? La page propose « Create an account » ; si la connexion échoue, la page d'inscription s'ouvre |
| Dépôt | crée le dépôt public **Archiveo** (ou Archiveo-app / Archiveo-ged si le nom est pris), règle les permissions, active la page publique, envoie le code |
| Publication | à chaque relance : envoie les changements ; si la version est déjà publiée, le numéro est augmenté automatiquement |
| Installateur | compile Archiveo et crée `installateur\Archiveo_Setup_X.Y.exe` sur votre PC (taille et empreinte SHA-256 au journal), puis ouvre le dossier |
| Suivi GitHub | attend la compilation faite par GitHub (jusqu'à 30 minutes), vérifie qu'elle réussit et affiche l'adresse de la release ; en cas d'échec, **extrait le journal des étapes en erreur** |
| Mises à jour | l'adresse GitHub est intégrée au logiciel : chaque Archiveo propose la nouvelle version à son démarrage |

La seule action demandée est l'autorisation de connexion à GitHub (GitHub ne permet pas de l'automatiser). Durée : 20 à 60 minutes la première fois (compilation).

## Le journal

- `Journal_Automatique\Tout_Automatique_AAAA-MM-JJ_HHMMSS.log` (un par lancement) et `Tout_Automatique_dernier.log` (le plus récent) ;
- `Journal_Automatique\demarrage.log` : les premières secondes (détection / installation de Python) ;
- contenu : date, système, versions, **chaque commande lancée avec sa sortie et son code retour**, durée de chaque étape, résumé final `[OK]` / `[ECHEC]`, adresses (dépôt, releases, page publique, mises à jour), installateur et SHA-256 ;
- en cas d'erreur, le journal s'ouvre tout seul : envoyez-le pour correction ;
- ces journaux ne sont jamais envoyés sur GitHub (`.gitignore`). Le journal du logiciel lui-même reste `Archiveo.log` (menu Outils).

Options (ajoutées après le nom du fichier) : `--sans-installateur`, `--sans-github`, `--sans-suivi`.

## Ensuite

- Nouvelle version : dézippez-la par-dessus le dossier et relancez le même fichier.
- Page publique : `https://VOUS.github.io/Archiveo/` ; téléchargements : `https://github.com/VOUS/Archiveo/releases`.
- **Signature de code** (supprime l'avertissement SmartScreen) : secrets GitHub `CODE_SIGN_PFX_BASE64` et `CODE_SIGN_PASSWORD`. Sans eux, la signature est ignorée.
- Le dépôt est public (le logiciel télécharge les mises à jour sans identifiant) et ne contient aucune donnée personnelle (`Data`, bases et journaux exclus).
- Forcer une republication : GitHub > Actions > « Publier une version » > Run workflow > « Republier ».
- Tests : `py -3 -m unittest discover -s tests -v`.

## La chaîne de mise à jour dans le logiciel

À chaque démarrage, Archiveo lit `update.json`, propose la version (Installer maintenant / Plus tard / Ignorer cette version), télécharge, vérifie l'empreinte SHA-256, sauvegarde l'ancienne version, remplace les fichiers (Data intact), redémarre et annonce la version avec ses nouveautés. **↩ Revenir à la version précédente** est dans la fenêtre Mises à jour.

## Honnêteté sur les tests

Le déroulement complet (connexion, dépôt, envoi, compilation locale, suivi GitHub, échecs, journal) a été exécuté avec des simulations de GitHub CLI, de la compilation et d'Inno Setup. **GitHub et Windows réels n'ont pas pu être contactés depuis l'environnement de développement** : si une étape échoue, le journal contient la raison.
