# Archiveo 13.10

GED personnelle locale : **atelier de retouche des vieux scans**, **OCR par IA** (RapidOCR) + Tesseract, aperçu permanent, **sauvegarde / restauration**, reconnaissance de styles exigeante (90 %), durées de conservation légales, mises à jour intégrées, installateur Windows.

## Obtenir le logiciel
**A. Installateur (recommandé)** : `creer_installateur.bat` -> `installateur\Archiveo_Setup_13.10.exe`.
**B. Dossier portable** : `build_exe.bat` -> `Archiveo_Application\Archiveo.exe`.
Prérequis : Python 3.12 ou 3.13 (« Add python.exe to PATH ») et Internet (dépendances, modèles OCR). Taille finale : environ 350 à 450 Mo (IA + OpenCV + Qt).

## Version 13.10 (26/12/2026) : fusion des destinataires écrits différemment
- **Plus > Outils > « 👥 Gérer les destinataires... »** : liste toutes les graphies (avec le nombre de documents et de fiches de paie) et propose des **regroupements** : mêmes mots à une faute de lecture près (« Clair DUPONT » = « Claire DUPONT »), ordre prénom / nom inversé, casse ou civilité différentes. « Paul DUPONT » et « Pauline DUPONT » ne sont jamais regroupés automatiquement.
- **Fusionner la sélection** (ou « Appliquer les suggestions », groupe par groupe, avec votre confirmation) : vous choisissez ou tapez le nom final ; tous les documents le reçoivent, les fiches de paie rejoignent le dossier de ce nom (l'orthographe choisie est celle du dossier), les anciens dossiers vides sont supprimés. Copie de la base avant.
- **Mémoire** : les anciennes graphies sont enregistrées ; à l'import suivant, « Clair DUPONT » devient automatiquement « Claire DUPONT ». Une graphie déjà connue (même nom, autre casse / ordre) est reprise sans demander.
- Un destinataire corrigé sur un seul document (menu « Corriger le client ») déplace aussi le fichier.
- Tests : 58.

## Version 13.9 (26/12/2026) : toujours la bonne version en ligne
- **Cause trouvée** : l'adresse `releases/latest/download/update.json` suit le drapeau « Latest » de GitHub, qui était resté sur la release **13.2** alors que des versions plus récentes existaient (ou n'avaient jamais été publiées).
- **Archiveo** ne se fie plus à ce drapeau : pour une adresse GitHub, il lit la **liste des releases** et choisit la **version la plus haute** (comparaison numérique : 13.10 > 13.9) parmi les releases publiées (ni brouillon ni pré-version) qui contiennent `update.json`. Si l'API GitHub est indisponible (limite de requêtes, réseau), il retombe sur l'adresse « latest ».
- **Publication** : après chaque publication directe, Archiveo force « Latest » sur la nouvelle release et le revérifie (réaffirmé si l'adresse annonce encore une autre version) ; les anciennes copies d'Archiveo qui lisent « latest » sont ainsi aussi corrigées.
- **Diagnostic** : signale « GitHub marque Latest la release X alors que Y existe ».
- Tests : 56.

## Version 13.8 (26/12/2026) : la fenêtre Mises à jour dit enfin ce qui est en ligne
- **Problème** : « Vous êtes à jour » s'affichait aussi quand la version annoncée en ligne par `update.json` était **plus ancienne** que la version installée (version pas encore publiée) : impossible de voir la différence.
- **Maintenant** : la fenêtre affiche toujours « version installée X, version en ligne Y (date) » ; si la version en ligne est plus ancienne, un avertissement l'explique et renvoie vers ARCHIVEO_TOUT_AUTOMATIQUE.bat (publication directe). Le **Diagnostic** commence par « Version annoncée en ligne par update.json : Y ; version installée : X → verdict » (disponible, à jour, ou plus ancienne que la vôtre), ou « update.json introuvable ».
- Tests : 55.

## Version 13.7 (26/12/2026) : fiches de paie rangées par destinataire
- **Fiches / bulletins de paie** : Bibliothèque / Rangement / **Destinataire** / Année (par exemple Fiches de paie / Claire DUPONT / 2025). Tous les autres documents restent en Rangement / Année.
- **Même personne, un seul dossier** : « Claire DUPONT », « DUPONT Claire » et « Mme Claire Dupont » (casse, accents, civilité et ordre prénom / nom ignorés) vont dans le même dossier ; deux personnes différentes restent séparées.
- **Destinataire illisible** : Archiveo le relit dans le texte du bulletin (civilité, libellé, bloc d'adresse, noms déjà connus) et l'enregistre ; sinon le dossier « Sans destinataire ».
- **Documents existants** : proposition unique au lancement (et commande Plus > Outils > « 📅 Ranger toute la bibliothèque ») ; sauvegarde de la base, journal CSV, annulation, dossiers vides supprimés. Le choix du dossier suit aussi la correction de la date ou du client (le fichier se déplace).
- Fenêtre de rangement : la destination affichée montre le dossier du destinataire pour une fiche de paie.
- Tests : 55.

## Version 13.6 (26/12/2026) : publication directe depuis votre PC
- **Problème** : la mise à jour n'apparaissait « pas en ligne » tant que la compilation de GitHub Actions (15 à 40 min, opaque en cas d'échec) n'avait pas abouti.
- **Correction** : `ARCHIVEO_TOUT_AUTOMATIQUE.bat` publie maintenant **lui-même** la release depuis votre PC, juste après la compilation locale : paquet de mise à jour (ZIP + update.json avec SHA-256), installateur, `SHA256SUMS.txt`, envoyés avec GitHub CLI (`gh release create`, ou remplacement si la release existe). Il **vérifie ensuite que `releases/latest/download/update.json` annonce la bonne version**.
- La compilation GitHub reste un filet de sécurité : elle ne remplace plus une release déjà publiée, et son échec n'est plus bloquant quand la publication directe a réussi. Option `--sans-publication-directe` pour l'ancien comportement.
- Prérequis : Windows, `build_exe.bat` qui aboutit (même compilation qu'avant), connexion GitHub (autorisation demandée par le .bat).
- Limite : `gh`, la compilation et la publication réelles n'ont pas pu être exécutés ici (flux testé avec un faux GitHub CLI et une fausse compilation).

## Version 13.5 (26/12/2026) : classement par année uniquement
- **Un seul rangement** : Bibliothèque / **Rangement / Année** (« Sans date » si la date est inconnue). Fini les dossiers par mois et par émetteur ; le choix « Organisation » disparaît de la fenêtre de rangement et de la création de style.
- **Documents existants** : au premier lancement, Archiveo propose de ranger toute la bibliothèque par année (une seule fois ; la commande reste dans Plus > Outils > « 📅 Ranger toute la bibliothèque par année »). Il déplace les fichiers **et leurs originaux conservés**, met la base à jour, supprime les dossiers devenus vides (mois, émetteurs comme « BUREAU 2000 ») et gère les noms identiques en ajoutant (1), (2)...
- **Sécurité** : copie de la base avant, journal CSV (`Data\Journaux\rangement_par_annee_*.csv`), bouton **↩ Annuler le dernier rangement**. Les documents « en attente » ou « à vérifier » ne sont pas touchés.
- **Date corrigée = fichier déplacé** : après « Corriger la date » ou « Relire les dates », le fichier rejoint le dossier de la bonne année.
- Tests : 51.

## Version 13.4 (26/12/2026) : plus aucun champ coupé
- **Cause** : fenêtres de 1 300 à 1 440 px de large créées sans tenir compte de l'écran. Avec la mise à l'échelle Windows (125 à 150 %, par exemple 1920 x 1080 vu comme 1280 x 720) ou sur un portable 1366 x 768, les formulaires étaient comprimés : « Valeur finale » n'affichait que « 25,96 » tronqué, et des boutons sortaient de l'écran.
- **Correction** : toutes les fenêtres (21) sont bornées à la zone disponible de l'écran (taille et taille minimale) ; tous les formulaires (11) passent en mode « ligne repliée » : si un champ ne tient pas à côté de son libellé, il se place dessous, sur toute la largeur.
- **Fenêtre « Où ranger ce document ? »** : colonne des champs élargie (4/7 au lieu de 5/6), largeur minimale du formulaire, champ de saisie jamais inférieur à 130 px, listes « Autres propositions » compactes (info-bulle) et boutons raccourcis en « 🎯 Sur le PDF » (info-bulle complète).
- Tests : 47. Limite : rendu non vérifié visuellement (PySide6 réel indisponible ici).

## Version 13.3 (25/12/2026) : installation de la mise à jour fiabilisée
- **Fermeture** : si Archiveo ne se terminait pas (fil d'arrière-plan), le script d'installation attendait en vain puis abandonnait. Archiveo ferme maintenant la base proprement, puis force sa sortie après 4 s ; le script attend le **processus exact** (par son numéro, sans confusion avec d'autres) et l'arrête de force après 15 s.
- **Fichiers verrouillés** (antivirus, indexation) : la copie réessaie (3 fois, 2 s), puis **restaure l'ancienne version** en cas d'échec.
- **Contrôles avant de fermer** : le dossier d'installation doit être modifiable (sinon message clair, rien n'est fermé) ; le paquet doit contenir `Archiveo.exe` et `_internal`.
- **Journal détaillé** `Data\Mises_a_jour\journal_mise_a_jour.txt` : chaque étape et les codes de robocopy. Au redémarrage, une **installation échouée est signalée** avec la raison, le journal et la marche à suivre (la version actuelle reste intacte).
- Bouton **🌐 Page des versions** dans la fenêtre Mises à jour (téléchargement manuel de l'installateur en cas de blocage).
- Tests : 47. Limite : le script .bat (robocopy, taskkill) n'a pas pu être exécuté ici (Linux) : il a été relu et contrôlé (ASCII, structure) mais pas lancé sous Windows.

## Version 13.2 (25/12/2026) : savoir si un document est déjà archivé (quatre niveaux)
- **Identique (certain)** : même fichier (SHA-256) **ou même texte** (empreinte du contenu normalisé : casse, accents, espaces et ponctuation ignorés) : un PDF réenregistré ou retéléchargé est reconnu. À l'import, le document est **ignoré** et le résumé dit à quel document archivé il correspond.
- **Très probable** : même émetteur et même numéro (numéros abîmés par l'OCR tolérés), ou texte et nombres à plus de 80 % communs, ou même mise en page et texte voisin. Le dialogue de rangement affiche l'avertissement avec la **raison** et un bouton « Ouvrir le document déjà archivé ».
- **Possible** : ressemblance plus faible (à vérifier) ; jamais bloquant.
- **Garde-fous** : montants ou numéros contradictoires = documents distincts (deux factures mensuelles d'un même émetteur ne sont pas des doublons) ; une date différente rétrograde le niveau.
- **Onglet Doublons** (Organisation) : groupes par niveau avec la raison, meilleur scan en premier, suppression seulement sur votre demande ; **🧬 Recalculer les empreintes** calcule aussi la mise en page de la 1re page des documents déjà archivés. 2 006 documents analysés en environ 5 s.
- Rien n'est supprimé automatiquement. Limite : deux scans différents d'une même feuille ne sont jamais « certains » (OCR et cadrage varient) ; ils sont classés « très probable » avec leurs raisons.
- Tests : 46.

## Version 13.1 (24/12/2026) : « aucune release publiée » alors que GitHub affiche une compilation réussie
- **Cause du diagnostic trompeur** : « Dernière compilation GitHub : réussie » regardait la dernière compilation *quelconque* (les tests en lancent une aussi), pas celle de la publication. Le diagnostic cible maintenant le workflow `release.yml` : absent du dépôt, jamais démarré, en cours, en échec (avec **l'étape en échec**, ex. « Compilation (PyInstaller) »), ou terminé mais publication ignorée.
- **Autorisation « workflow » de GitHub** : sans elle, GitHub refuse d'enregistrer ou d'exécuter les fichiers de publication. `ARCHIVEO_TOUT_AUTOMATIQUE.bat` la demande à la connexion (ou la rajoute à une connexion existante), vérifie ensuite que « Publier une version » existe dans le dépôt, et suit la compilation de ce workflow uniquement.
- **Python de la compilation GitHub** : `build_exe.bat` acceptait seulement `py -3` (qui peut choisir une version non compatible sur l'image GitHub). Il obéit maintenant à `ARCHIVEO_PY`, que la publication fixe sur le Python 3.12 installé ; la version utilisée est écrite dans le journal GitHub.
- Tests : 42.

## Version 13.0 (24/12/2026) : fiabilité, alertes, téléphone, Factur-X, interface épurée
**Déjà présents (non refaits) :** sauvegarde chiffrée par mot de passe, dossier justificatif en un PDF avec signets (Exporter), import par e-mail, recherche en phrases. **Non inclus :** IA locale de suggestions (effort élevé, à décider séparément).

**Nouveautés**
- **🧪 Contrôle de fiabilité de la lecture** (Plus d'outils, ou page Outils) : relit tous les documents classés et compare avec ce que vous avez validé ; taux d'accord par champ (date, valeur finale, numéro, émetteur, client), liste des écarts, export CSV. C'est la mesure à regarder sur vos vrais documents.
- **Alertes intelligentes** dans le bloc « À surveiller » (et au démarrage) : **montant inhabituel** (±30 % par rapport aux derniers documents du même émetteur et type) et **document manquant** dans une série mensuelle régulière (tient compte du jour habituel d'arrivée : une fiche de paie du 30 n'est pas « en retard » le 24). « Ignorer » mémorise l'alerte.
- **Total des valeurs** : sous la recherche, « Σ 1 319,10 € sur 2 documents avec valeur » pour la sélection affichée (répond à « combien d'électricité en 2025 ? » avec la recherche en phrases).
- **📱 Importer depuis mon téléphone** : un petit serveur local, démarré à la demande, secret et limité à votre réseau Wi-Fi ; adresse (et code QR si le module `qrcode` est présent) à ouvrir sur le téléphone ; photos (plusieurs = un document à plusieurs pages) ou PDF ; arrêt à la fermeture de la fenêtre. HTTP non chiffré : réseau domestique uniquement.
- **Factur-X / ZUGFeRD** : si le PDF contient le XML de la facture, émetteur, numéro, date et montant sont lus **exactement**, sans OCR (« Lue dans le XML Factur-X »). Peu fréquent pour les particuliers.

**Interface épurée (rien n'est supprimé)**
- **Barre latérale** : 6 entrées au lieu de 11 ; « À classer » et « À vérifier » n'apparaissent que s'il y a quelque chose à traiter ; styles, sauvegarde, journal et outils sont repliés sous « ⋯ Plus » (ils s'ouvrent seuls quand vous y allez).
- **Barre du haut** : recherche, Scanner, Mises à jour. Le **thème** et le **rappel des échéances** sont dans ⚙ Paramètres.
- **Tableau de bord** : 3 boutons (Scanner, Importer ▾, Plus d'outils ▾) à la place de 9 ; le bloc « À surveiller » disparaît quand il est vide ; actions regroupées dans un menu.
- **Documents** : 4 boutons + « Plus d'actions » (les relectures, corrections, exports et réglages y sont en sous-menus) ; filtres secondaires derrière « Filtres ▾ » (affichés d'eux-mêmes quand l'un est actif).
- 42 tests automatiques. Limites : interface Qt contrôlée avec une simulation (les pages se construisent sans erreur), serveur téléphone testé en local, pas sur un vrai téléphone ni sous Windows.

## Version 12.12 (24/12/2026) : diagnostic des mises à jour (erreur 404)
- **Erreur « HTTP 404 »** : l'adresse `releases/latest/download/update.json` n'existe pas tant qu'**aucune release** contenant `update.json` n'est publiée (compilation GitHub pas terminée ou en échec), ou si le dépôt est **privé**. Le message est maintenant explicite.
- **🩺 Diagnostic** (fenêtre Mises à jour, lancé aussi automatiquement après une erreur) : interroge GitHub et dit précisément : dépôt introuvable ou privé, aucune release, release sans `update.json`, pré-version seule, compilation en cours / réussie / **échouée** (avec le lien).
- **Dépôt toujours public** : le fichier tout automatique force la visibilité publique (un dépôt réutilisé pouvait être privé).
- **Sonde finale** : à la fin de la publication, le fichier tout automatique vérifie que `update.json` répond vraiment (version lue au journal) et sinon le dit.
- Case de démarrage : libellé « à chaque démarrage » (et non plus « une fois par jour »).
- Tests : 33.

## Version 12.11 (24/12/2026) : un seul fichier, `ARCHIVEO_TOUT_AUTOMATIQUE.bat`
- **Un double-clic fait tout** : installe Python / Git / GitHub CLI / Inno Setup si besoin, connecte votre **compte GitHub** (autorisation dans le navigateur ; ouvre la page de création de compte si la connexion échoue), crée le **dépôt** public Archiveo et y envoie le code (numéro de version augmenté seul si déjà publié), compile Archiveo et crée **l'installateur** `installateur\Archiveo_Setup_X.Y.exe` (taille et SHA-256 au journal), puis **suit la compilation GitHub** jusqu'à la release (extrait des erreurs si elle échoue).
- **Journal complet** : `Journal_Automatique\Tout_Automatique_AAAA-MM-JJ_HHMMSS.log` (+ `Tout_Automatique_dernier.log`, `demarrage.log`) : chaque commande, sa sortie et son code retour, la durée de chaque étape, le résumé `[OK]` / `[ECHEC]`, les adresses. En cas d'erreur le journal s'ouvre tout seul. Jamais envoyé sur GitHub.
- Les anciens `github_setup.bat` et `publier.bat` sont remplacés par ce fichier (même moteur, relancer le même fichier pour chaque nouvelle version). Options : `--sans-installateur`, `--sans-github`, `--sans-suivi`.
- Tests : 32. Limite : GitHub et Windows réels non contactés depuis l'environnement de développement (simulations de GitHub CLI, de la compilation et d'Inno Setup).

## Version 12.10 (24/12/2026) : mises à jour configurées de A à Z
- **Correction importante du script d'installation de la mise à jour** : `robocopy /XD Data` excluait *tout* sous-dossier nommé « data » (y compris ceux des bibliothèques embarquées), qui n'étaient alors pas mis à jour. Seul le dossier `Data` **de la racine** est maintenant exclu (sauvegarde, copie et restauration).
- **Adresse intégrée à toute compilation** : `build_exe.bat` écrit `assets/update_url.txt` d'après le dépôt GitHub du dossier (rien ne se passe, sans erreur, s'il n'y a pas de dépôt). Plus de compilation « muette ».
- **Après une mise à jour** (ou un retour arrière), Archiveo dit quelle version tourne maintenant, avec les nouveautés du CHANGELOG, une seule fois.
- **↩ Revenir à la version précédente** (fenêtre Mises à jour) : restaure la version sauvegardée avant la dernière mise à jour ; votre dossier Data n'est pas touché ; la version actuelle est elle-même sauvegardée.
- Chaîne complète : `publier.bat` > GitHub teste, compile, crée installateur + `update.json` + page publique > chaque Archiveo vérifie à chaque démarrage > propose > télécharge > contrôle SHA-256 > sauvegarde > installe > redémarre > annonce la version (et retour arrière possible).
- Tests : 30. Limite : installation réelle d'une mise à jour (robocopy, exe compilé) et vérification sur github.com non exécutées ici.

## Version 12.9 (24/12/2026) : vérification des mises à jour à chaque démarrage, avec retour visible
- **Causes corrigées** : (1) sans adresse de mise à jour (compilation locale), la vérification était silencieuse ; (2) une vérification toutes les 30 minutes seulement : relancer le logiciel pour tester ne faisait rien ; (3) aucun retour quand on était à jour ou en cas d'échec.
- **À chaque démarrage**, Archiveo vérifie (sauf si la case est décochée dans « Mises à jour »). Résultat toujours visible : barre d'état (« Archiveo est à jour (version X) », « version Y disponible », ou l'erreur), journal, et ligne « Dernier contrôle au démarrage » de la fenêtre **Mises à jour**.
- **Sans adresse configurée**, Archiveo le dit (une fois, désactivable) et propose de la saisir. Vous pouvez saisir simplement **`VOUS/Archiveo`** ou `https://github.com/VOUS/Archiveo` : l'adresse du update.json de la dernière release en est déduite.
- **Adresse intégrée à toute compilation** : `assets/update_url.txt` est maintenant écrit et versionné par `github_setup.bat` / `publier.bat` (et par GitHub à chaque release), donc aussi présent quand vous compilez vous-même avec `build_exe.bat`.
- Tests : 28 (adresse de dépôt acceptée sous 5 formes, écriture de l'adresse).
- Limite : la vérification réelle sur github.com n'a pas pu être exécutée ici (adresse, réponses « à jour », « échec » et « disponible » testées avec des simulations).

## Version 12.8 (24/12/2026) : bulletins de paie, le net à payer et non le brut
- **Cause trouvée** : quand les intitulés d'un bulletin sont en colonnes (« Salaire brut | Net imposable | Net à payer » puis une ligne de valeurs, ou une liste d'intitulés suivie d'une liste de valeurs, ce que donne souvent le texte d'un PDF), Archiveo prenait la **première** valeur après l'intitulé, c'est-à-dire le brut.
- **Lecture en colonnes** : la valeur est maintenant celle du **même rang** que l'intitulé (ou la plus proche en position) ; tolère « (en euros) » intercalé et moins de valeurs que d'intitulés. Même correction pour les factures (« Total HT | TVA | Total TTC »).
- **Bulletins** : « Net à payer » (y compris « Net à payer avant impôt sur le revenu », « Net à percevoir », « Net à verser ») est prioritaire ; brut, net imposable, cotisations et cumuls sont écartés. **« Net payé » (après prélèvement à la source) reste proposé dans la liste des valeurs** ; si vous préférez ce montant pour un employeur, corrigez une fois : Archiveo l'apprend (libellé appris prioritaire).
- **Bulletins déjà archivés** : **📅 Relire ▾ > Les valeurs finales...** propose la correction.
- Tests : 9 dispositions de bulletins + factures en colonnes (anciens résultats : brut dans 6 cas sur 9).
- Limite : vérifié sur des textes de test, pas sur vos vrais bulletins ni sur votre scanner.

## Version 12.7 (24/12/2026) : le logiciel s'appelle Archiveo ; hébergement GitHub sans question
- **Nom : Archiveo** (sans accent) dans le logiciel, l'installateur, les raccourcis, la documentation et le dépôt GitHub. L'installateur supprime les anciens raccourcis « Archivéo » ; vos données (dossier Data, base, réglages) ne bougent pas.
- **`github_setup.bat` : zéro question.** Installe Git et GitHub CLI si besoin, vous connecte à GitHub (une autorisation dans le navigateur), crée le dépôt public **Archiveo**, règle les permissions des workflows, active la page publique de téléchargement et envoie tout. GitHub compile et publie la release.
- **`publier.bat` : zéro question.** Envoie les changements ; si la version est déjà publiée, le **numéro est augmenté automatiquement** (CHANGELOG complété) ; sans changement : « Rien de nouveau ».
- **Page publique** `https://VOUS.github.io/Archiveo/` générée à chaque release (bouton de téléchargement, nouveautés, aide SmartScreen, empreintes).
- 24 tests automatiques (dont les outils de publication). Voir `GITHUB.md`.
- Limite : GitHub lui-même n'a pas pu être contacté depuis l'environnement de développement (GitHub CLI simulé).

## Version 12.6 (24/12/2026) : mise à jour proposée au démarrage + publication GitHub automatique
- **Au démarrage**, Archiveo vérifie en tâche de fond s'il existe une mise à jour (adresse GitHub intégrée à la compilation, ou adresse saisie dans « Mises à jour ») et **la propose** : « Archiveo X.Y est disponible », nouveautés, **Installer maintenant / Plus tard / Ignorer cette version**. Au plus une vérification toutes les 30 minutes ; désactivable. L'installation vérifie l'empreinte SHA-256, sauvegarde la version actuelle et conserve le dossier Data.
- **GitHub de A à Z** (voir `GITHUB.md`) : `github_setup.bat` (une fois) crée le dépôt et envoie le code ; ensuite `publier.bat`. À chaque nouvelle version, **GitHub Actions** exécute les tests, compile Archiveo, crée l'installateur Windows, génère `update.json` (SHA-256) et publie la release avec les notes du CHANGELOG. Signature de code optionnelle (secrets).
- **Tests automatiques** (`tests/`, 19 contrôles) lancés avant chaque publication et à chaque envoi ; `py -3 -m unittest discover -s tests -v` en local.
- Outils : `outils/changer_version.py` (numéro de version partout + entrée de CHANGELOG), `outils/notes_version.py` (notes de release).
- Limites : les workflows GitHub n'ont pas pu être exécutés depuis cet environnement (validation du YAML, des scripts et du flux Git en local) ; le dépôt doit être **public** pour que le logiciel télécharge les mises à jour sans identifiant.

## Version 12.5 (24/12/2026) : importer et retoucher en lot
- Le bouton **Importer + retoucher** devient **Importer + retoucher en lot** (tableau de bord). Vous choisissez des **fichiers** ou un **dossier** (sous-dossiers inclus), puis l'atelier scan s'ouvre **une seule fois** : réglez la retouche (préréglage, mode, luminosité, contraste, fond, redressement, résolution, OCR...) et cliquez sur **✔ Appliquer à tous les fichiers**.
- La liste **« Aperçu sur »** permet de vérifier vos réglages sur n'importe quel fichier du lot sans les refaire. La rotation et l'inclinaison réglées s'appliquent à toutes les pages de tous les fichiers ; le recadrage manuel page par page n'est pas repris (utilisez le recadrage automatique).
- La retouche et l'OCR tournent fichier après fichier avec une barre de progression ; un fichier illisible ne bloque pas le lot (il est importé tel quel, avec un avertissement). Chaque original est conservé avec son document retouché, puis les fichiers passent un à un dans la fenêtre de rangement habituelle.
- **Importer tout sans retouche** importe les fichiers d'origine ; **Annuler l'import** abandonne le lot.
- Limites : vérifié avec un atelier et un moteur de retouche simulés (réglages identiques pour tous les fichiers, échec isolé, aperçu changeable), pas sur de vrais PDF.

## Version 12.4 (21/12/2026) : apprentissage étendu, numérisation en lots, rappels d'échéance
**2. Reconnaissance**
- **Numéro de document et émetteur** apprennent de vos corrections comme la date, la valeur finale et le client : libellé du bon numéro appris (« Identifiant adhérent »), libellé refusé écarté ; un émetteur refusé pour un style n'est plus reproposé, et une variante d'orthographe est ramenée à l'émetteur validé (« Societe Gamma » → « Societe Gamma Assurances »). Menus **🧠 Corriger ▾** et **📅 Relire ▾** : numéro et émetteur ajoutés ; **🎯 Sélectionner sur le PDF** aussi ; page **🧠 Apprentissage...** : deux champs de plus.
- **Quasi-doublons** : un même document numérisé deux fois à des qualités différentes est détecté (texte très proche, mêmes nombres, montants non contradictoires ; une facture du mois suivant n'est pas prise pour un doublon). Page Organisation > Doublons : les groupes « ≈ 85 % » listent le meilleur scan en premier (conservé) ; à l'import, un avertissement indique le document déjà archivé qui ressemble.
- **Découpage de lot par intercalaires** : **🖨 Feuille intercalaire** (tableau de bord) prépare des feuilles à imprimer (bande noire + consigne). Glissées entre les documents dans le chargeur, elles sont reconnues (même légèrement penchées) et, comme les pages blanches, ignorées en ouvrant un nouveau document. Case « Découper le lot en documents » dans l'onglet « Traitement et OCR » du scanner : la fenêtre de découpage s'ouvre avant l'import.

**3. Numérisation**
- **Profils de numérisation** (onglet « Numérisation ») : enregistrez les réglages d'un type de document (Factures, Vieux courriers, Tickets...) et rechargez-les en un clic.
- **Alerte « renumériser ? » à l'import** : pour un document numérisé, résolution effective, contraste, papier jauni et inclinaison sont mesurés ; si le scan est faible ou moyen, un avis s'affiche dans la fenêtre de rangement avec **🖨 Renumériser avec les réglages conseillés** : le scanner s'ouvre préréglé (modifiable).

**4. Échéances**
- **Rappels de documents** : les dates à venir précédées d'un libellé (échéance, à régler avant, renouvellement, fin de garantie / contrat, expiration, validité, résiliation avant le...) deviennent des rappels, détectés à l'import et sur demande (« Détecter les rappels » ou Relire > Les rappels). Les relevés bancaires et fiches de paie sont ignorés ; un rappel ignoré n'est pas recréé.
- **Tableau de bord « Échéances à venir (90 jours) »** : rappels, échéances de sujets et fins de conservation, avec les retards en rouge ; actions Fait, Reporter 7 jours, Ignorer, Ouvrir le document, Ajouter un rappel manuel.
- **Rappel au démarrage** : notification Windows (zone de notification), fenêtre, ou aucun (choix sur la carte).
- **📅 Exporter (.ics)** : fichier calendrier (journée entière, alarmes à J-7 et J-1) pour Outlook, Google Agenda ou un téléphone.
- Limites : détection des rappels et des quasi-doublons vérifiée sur des textes de test ; scanner réel, notification Windows et rendu Qt non essayés ici.

## Version 12.3 (20/12/2026) : numérisation calibrée automatiquement, avec votre validation
- **Calibrage avant numérisation** : quand vous cliquez sur **▶ Numériser** (vitre), Archiveo fait d'abord un aperçu en couleur (150 dpi), l'analyse, propose des réglages, puis vous demande : **« Numériser avec ces réglages »** ou **« Corriger d'abord »**. Rien n'est imposé : tous les réglages (couleur, résolution, luminosité, contraste, type, zone, retouche) restent modifiables, et **↩ Annuler les réglages automatiques** rétablit vos valeurs précédentes. Case à décocher dans l'onglet « Numérisation » si vous préférez numériser directement ; le bouton **✨ Aperçu + calibrage automatique** lance l'analyse à la demande.
- **Ce qui est mesuré** : zone du document quand il est plus petit que la vitre (ticket, papier à en-tête réduit) ; **couleur utile** (logo, tampon, photo) ou niveaux de gris ; **résolution** d'après l'interligne (petits caractères : 400 dpi, gros : 200 dpi, 300 par défaut ; document dégradé : 400 minimum) ; **luminosité et contraste du scanner** d'après le fond du papier et la force de l'encre ; **papier jauni** (balance des blancs : un papier jauni n'est plus pris pour de la couleur), **pâle**, **fond sombre**, **page penchée** ; type de document (texte, mixte, photo).
- **Retouche conseillée** : « Vieux document jauni », « Photocopie pâle », « Couleur propre », « Photo de document » ou « Automatique », sauf si vous avez choisi vous-même un préréglage. Si le document est dégradé, l'**atelier scan s'ouvre avant l'import** pour vérifier et corriger.
- **Après la numérisation** : la page obtenue est analysée à son tour (état du papier, résolution suffisante ou non, retouche) et un conseil s'affiche.
- **Chargeur (ADF)** : l'aperçu est impossible sans faire passer une page ; le bouton ✨ numérise alors une **page d'essai** (avec confirmation) et vous demande de la remettre en tête de pile.
- Limites : l'analyse n'a été vérifiée que sur des pages de synthèse (propre, petits et gros caractères, jauni, pâle, logo et tampon, ticket sur vitre, page penchée), pas sur un vrai scanner ; la luminosité et le contraste dépendent du pilote (voir l'avis de l'onglet « Image et zone »).

## Version 12.2 (20/12/2026) : la valeur finale et le client bénéficient du même système que la date
- **Lecture tolérante des montants (vieux scans)** : « 5S,OO », « 55 , 00 », « 1'234,50 », « 1,234.56 » (écriture anglaise, qui était lue à tort « 1,23 »), « 1 2 3 4,56 », « 1234 56 » (virgule perdue, avec pénalité), « 84.6 », libellés abîmés (« T0TAL TTC », « Nct a payer »), montant sur la ligne suivante. Correction au passage : « Ancien solde » est maintenant bien pénalisé.
- **Client / destinataire reconnu sans zone de style** : libellés (« Destinataire », « Facturé à », « Client », « Titulaire », « Assuré », « Locataire »...), civilités (« Madame Claire Dupont »), bloc d'adresse du destinataire, et **clients déjà connus** (un nom abîmé par l'OCR, « Mme Cl aire DUPONT », est ramené à l'orthographe que vous avez déjà validée). Le champ « Client / destinataire » est toujours visible dans la fenêtre de rangement, avec ses autres propositions.
- **🎯 Sélectionner sur le PDF** pour la valeur finale et pour le client (comme pour la date) ; la zone peut être mémorisée dans le style (« montant », « client »).
- **Apprentissage** : le libellé de la bonne valeur (« Solde restant dû », « Patient »...) est appris par style et par émetteur ; celui de la valeur refusée est écarté. Les libellés trop généraux (« total », « montant ») ne sont pas appris pour ne pas fausser la lecture. Page **🧠 Apprentissage...** : choix du champ (date, valeur finale, client), statistiques, libellés modifiables.
- **🧠 Corriger ▾** (La date / La valeur finale / Le client) et **📅 Relire ▾** (Les dates / Les valeurs finales / Les clients) sur la page Documents, avec relecture proposée des documents du même style ou émetteur.
- **Seconde lecture ciblée** étendue aux lignes de valeur finale (types de document avec montant) et de client (lecture globale faible).
- Si le moteur IA est seul disponible, la lecture d'une zone tracée sur un scan l'utilise désormais.

## Version 12.1 (20/12/2026) : lecture des dates des vieux scans
- **Lecture tolérante des dates abîmées** : chiffres confondus avec des lettres (« l2/O3/l998 »), chiffres séparés (« 1 2/0 3/19 98 »), virgules (« 12,03,1998 »), barres lues comme des « l » (« 12l03l1998 »), séparateurs perdus (« 12 03 1998 », accepté seulement si la date est bien placée), années avec apostrophe (« 12/03/'98 »), mois mal lus (« rnars », « d3cembre », « ao0t », « janv1er »).
- **Documents anciens** : les dates à partir de 1950 sont maintenant acceptées (avant : 1985), avec une légère pénalité en dessous de 40 ans pour ne pas confondre avec une date de naissance.
- **Seconde lecture ciblée** : pour un scan dont la date est absente ou incertaine (ou dont la lecture globale est faible), Archiveo relit en détail uniquement les lignes qui ressemblent à une date (zoom x2, contraste, noir et blanc) et ajoute le résultat à la recherche de la date. Le texte archivé n'est pas modifié.
- Les documents déjà archivés profitent de la lecture tolérante : **📅 Relire les dates...** (page Documents) ou **🧠 Corriger la date...** (liste des dates candidates).
- Limites : la seconde lecture ciblée n'a pu être vérifiée qu'avec un moteur OCR simulé ; une date très effacée reste à entourer avec **🎯 Sélectionner la date sur le PDF**.

## Version 12.0 (20/12/2026) : resélection de la date et version optimisée
**Cette version regroupe aussi les correctifs 10.10.1 à 10.12 (voir plus bas).**
- **🎯 Sélectionner la date sur le PDF** : dans la fenêtre de rangement (à côté du champ « Date exacte ») et dans « Corriger la date... », tracez un rectangle autour de la bonne date sur le PDF. Archiveo lit le texte de la zone (ou fait l'OCR de la zone sur un scan), reconnaît la date, même abîmée (« l2/O3/2O25 »), et la place dans le champ. Si le document a un style, il propose de mémoriser cet emplacement comme zone « date » du style. Le libellé qui précède la date est appris comme d'habitude.
- **Recherche plein texte indexée (SQLite FTS5)** : insensible aux accents (« electricite » trouve « électricité »), plusieurs mots combinés (« electricite fonciere »), début de mot (« assur »). Mesure sur une base de test de 5 000 documents de 6 Ko : recherche d'une référence **2 ms contre 62 ms** avec l'ancienne méthode. Si rien n'est trouvé, la recherche « contient » (milieu de mot) reprend. Les index de la base sont créés ou reconstruits automatiquement au premier démarrage (quelques secondes avec beaucoup de documents).
- **Listes plus légères** : le texte intégral n'est plus chargé pour afficher la liste (5 000 lignes : 39 ms au lieu de 92 ms dans le test), le tableau se remplit d'un seul coup, la saisie dans la recherche et le changement d'aperçu sont temporisés (250 ms / 120 ms), l'affichage est limité aux 1 500 premiers résultats avec un avertissement.
- **Doublons détectés avant l'OCR** : un fichier déjà archivé (même contenu) est écarté tout de suite, sans lecture ni nettoyage. Gain important sur les dossiers surveillés et les réimports.
- **Mémoire bornée** (24 dernières lectures OCR), compteur « conservation à surveiller » calculé directement en base.
- **⚡ Optimiser la base** (page Outils et diagnostic) : instantané de sécurité, analyse, reconstruction de l'index de recherche, compactage, avec tailles, durées et temps d'une recherche test.
- Le journal indique le temps de démarrage et les listes lentes (« Fenetre principale prete en X s »).
- Honnêteté : les mesures ci-dessus viennent d'un jeu de test, pas de votre PC ; le journal `Archiveo.log` donnera vos propres temps.

## Version 10.12 : une reconnaissance des dates qui évolue avec vos corrections
- **🧠 Corriger la date...** (page Documents) : PDF à côté de la liste des dates lues dans le texte (avec le libellé qui précède chacune et des repères « libellé appris », « libellé écarté », « impression / import ? »), ou saisie, ou sélection sur le PDF. La date, le rangement par année/mois et la durée de conservation sont mis à jour.
- **Apprentissage dans les deux sens** : le libellé de la bonne date est appris (priorité) ; le libellé de la mauvaise date est écarté pour ce style / cet émetteur (pénalité) ; réhabilité si vous le rechoisissez. Même chose à l'import quand vous modifiez la date proposée.
- Après une correction, relecture proposée des documents du même style ou émetteur, avec aperçu des changements.
- **🧠 Apprentissage...** : taux de réussite, libellés appris et écartés par style et émetteur (ajout manuel, suppression, réinitialisation).

## Version 10.11 : Archiveo apprend où est la date de chaque document
- Libellés de date appris par style et émetteur ; origine de la date affichée sous le champ (orange si incertaine ou si c'est la date du jour) ; autres propositions avec leur contexte ; dates de rattachement / affiliation / adhésion / inscription / souscription / ouverture traitées comme secondaires.
- **Outil de diagnostic** : `tester_champs.bat` (glissez un PDF) liste toutes les dates trouvées avec note, libellé et contexte, plus émetteurs, numéros et valeurs ; rapport dans `Data\Temp\diagnostic_champs.txt`.

## Version 10.10.2 : la vraie date du document
- Dates d'impression, de téléchargement, de numérisation et d'import écartées (« imprimé le », « téléchargé le », en-tête et pied de page de navigateur, date du jour parmi d'autres dates) ; fin de période pour relevés et bulletins ; zone de style contrôlée par le texte.
- **📅 Relire les dates...** : relit les dates des documents déjà classés (suspects : à 3 jours ou moins de l'import) avec aperçu avant application. Colonne « Date du document » ; documents récents « importé le ».

## Version 10.10.1 : correctif de la fenêtre de rangement
- Corrige « 'ValidateDialog' object has no attribute 'alt_row' » (listes « Autres propositions » rattachées à la mauvaise fenêtre).

## Version 10.10 (19/12/2026) : lecture des dates, émetteurs, numéros, valeurs et types
- **Dates** : toutes les dates du document sont repérées (jj/mm/aaaa, jj.mm.aa, 12 mars 2025, 1er avril 2025, 2025-03-12, « mars 2025 »), avec correction des erreurs d'OCR (O/0, l/1, S/5) et des mois abîmés (« fevr. », « decembr »). Chaque date est notée selon son contexte : « date de facture », « émis le », « Lyon, le » la favorisent ; échéance, « avant le », validité, prélèvement, naissance, jusqu'au l'écartent ; les dates du début du document sont favorisées ; une date impossible ou trop lointaine est rejetée. Pour les relevés de compte et fiches de paie, la **fin de période** (« du 01/03 au 31/03 ») l'emporte sur la date d'édition.
- **Émetteurs** : les émetteurs que vous avez déjà classés sont d'abord cherchés dans le texte (en-tête surtout) ; sinon mentions légales (SA, SAS, « au capital de », RCS, SIRET), noms de domaine et lignes d'en-tête plausibles ; adresses, destinataires, mots de document et lignes avec montants sont écartés (fini « la première ligne du document »).
- **Émetteur rattaché au style** : un style qui a un émetteur mémorisé l'applique tel quel, sans relire la zone (fini les « E0F 5A »). Un style sans émetteur adopte celui que vous confirmez au premier classement. Si une zone du style est illisible (valeur, date, numéro, émetteur), la lecture du texte complet prend le relais au lieu de laisser le champ vide ou faux.
- **Numéros** : n° de facture, de contrat, de dossier, de police, référence, y compris quand l'étiquette et la valeur sont sur deux lignes ; téléphones, SIRET, IBAN et dates ne sont plus pris pour des numéros ; les erreurs d'OCR dans un numéro (FA-2O25-OO4512) sont corrigées.
- **Valeurs** : « net à payer », « total TTC », « montant à régler », « nouveau solde », « net payé » en priorité, plutôt en fin de document ; HT, TVA, anciens soldes et acomptes écartés ; conversion des francs conservée.
- **Types** : Facture, Avoir, Devis, Fiche de paie, Relevé bancaire, RIB, Avis d'imposition, Taxe foncière, Quittance, Contrat, Assurance, Attestation, Courrier ; le titre du document pèse plus que le corps du texte.
- **Autres propositions** : dans la fenêtre de rangement, chaque champ (émetteur, numéro, valeur, date) a une liste « Autres propositions… » avec les autres candidats trouvés dans le document : un clic remplace la valeur.
- Limite : calibré sur des textes types ; vos documents réels peuvent révéler des cas à ajuster (envoyez un exemple et le résultat attendu).

## Version 10.9 (19/12/2026) : reconnaissance des scans, redirection vers un style connu
- **Texte habituel du style** : pour chaque style, Archiveo apprend les mots qui reviennent dans ses documents déjà classés (libellés fixes, nom de l'émetteur...), pondérés par leur rareté d'un style à l'autre. Ce critère ne dépend ni de la position ni du cadrage du scan : un scan décalé, incliné ou recadré est rattaché à son style par son texte. Il ne déclenche jamais la reconnaissance automatique seul (plafond 89 % ; 80 % pour un style confirmé par un seul document) : une confirmation est demandée, puis le style apprend cette variante de mise en page et les scans suivants sont reconnus tout seuls.
- **Redirection d'un style « inconnu »** : quand aucun style ne dépasse le seuil, Archiveo n'ouvre plus directement l'assistant « Nouveau style » : il affiche d'abord vos styles connus, **du plus proche au plus éloigné** (score et détail du calcul), à côté de l'aperçu du document. « Rattacher à ce style » lit le document avec les zones de ce style et l'enrichit ; « Aucun : nouveau style » ouvre l'assistant ; « Plus tard » met le document en attente. Cette étape n'apparaît que si le meilleur candidat atteint 20 % ; elle se désactive dans Paramètres (« Style inconnu : me proposer d'abord mes styles connus »).
- Dans l'assistant « Nouveau style », le bouton **↪ C'est un style déjà connu...** permet de rattacher le document à n'importe quel style de la liste.
- Après « Non, c'est un nouveau style », le candidat refusé n'est plus reproposé.
- **Documents déjà classés** : page Documents > **🎨 Appliquer un style...** rattache un ou plusieurs documents à un style connu (émetteur, numéro, valeur, date relus avec les zones du style ; le rangement ne change pas).
- Les corrections de valeurs sur un style connu continuent de proposer le déplacement des zones (version 10.0).
- Pour vérifier l'effet : jouez le Corpus (`tester_corpus.bat`) avant et après la mise à jour.

## Version 10.8 (19/12/2026) : changer l'emplacement des données
- **Paramètres > Emplacement des données** : le chemin actuel est affiché ; **📁 Changer l'emplacement...** déplace (ou copie) la base, la bibliothèque, les originaux, la configuration et, au choix, les sauvegardes vers le dossier de votre choix (disque secondaire, clé ou disque externe...). Si le dossier choisi n'est pas vide, Archiveo crée un sous-dossier « Archiveo_Data ».
- **Sécurité** : espace disque vérifié, copie avec barre de progression, base copiée de façon cohérente, chemins des documents recalés, contrôle d'intégrité et de présence de chaque fichier **avant** de basculer ; en cas de problème, l'ancien dossier reste intact. « Déplacer » supprime l'ancien dossier au démarrage suivant, seulement après vérification ; « Copier » le conserve.
- **Avertissements** : dossier réseau ou synchronisé (OneDrive, Dropbox...) : SQLite peut s'y corrompre.
- **Utiliser un dossier existant...** : reprend un dossier de données (après réinstallation ou copie manuelle).
- L'emplacement est mémorisé dans `%LOCALAPPDATA%\Archiveo\emplacement.json`, hors du dossier du programme : il survit aux mises à jour et aux réinstallations. Si le disque est débranché au démarrage, Archiveo l'indique au lieu de créer une bibliothèque vide en silence.
- Si vous avez déplacé le dossier à la main, les chemins des documents sont réparés automatiquement au démarrage quand les fichiers se trouvent dans le dossier de données actuel.

## Version 10.7 (16/12/2026) : correctif « le fichier est utilisé par un autre processus » (WinError 32)
- **Cause** : l'aperçu du PDF gardait le fichier ouvert ; Windows interdit alors de le déplacer ou de le supprimer. Cela touchait notamment « Classer / déplacer... » sur un document en attente (dossier `_En attente`).
- **Correctif** : l'aperçu lit désormais le PDF en mémoire (aucun verrou) ; les aperçus sont fermés avant tout déplacement ou suppression ; les déplacements et suppressions réessaient pendant quelques secondes si un antivirus ou l'indexation Windows tient brièvement le fichier ; en dernier recours, le fichier est copié au bon endroit et l'ancien est supprimé au prochain démarrage (liste `Data\Config\a_supprimer.txt`).
- Si le PDF est ouvert dans votre lecteur PDF (Edge, Acrobat...), Archiveo l'indique clairement au lieu d'afficher une erreur générale : fermez le lecteur et recommencez.

## Version 10.6 (16/12/2026) : suppression de plusieurs documents
- Dans la page Durées de conservation > Mes documents, sélection multiple avec **Ctrl + clic** ou **Maj + clic** (Ctrl+A pour tout sélectionner).
- **🗑 Supprimer la sélection** supprime tous les documents sélectionnés en une fois, avec le même choix « Tout supprimer » / « Retirer de la liste seulement », un instantané de la base et un avertissement si certains sont encore dans leur durée légale.
- L'aperçu reste celui de la ligne active ; la liste et l'aperçu sont actualisés après suppression.

## Version 10.5 (16/12/2026) : supprimer depuis les durées de conservation
- Bouton **🗑 Supprimer le document** dans la page Durées de conservation > Mes documents. Il applique la même procédure que la page Documents : confirmation, avertissement si le document est encore dans sa durée légale, choix « Tout supprimer » (PDF, original, versions) ou « Retirer de la liste seulement », instantané de la base avant l'opération.
- Après suppression, la liste et l'aperçu sont actualisés.

## Version 10.4 (16/12/2026) : aperçu et ouverture depuis les durées de conservation
- Page **Durées de conservation > Mes documents** : la liste est désormais à gauche et un **aperçu du PDF** à droite. Il s'affiche dès qu'une ligne est sélectionnée, y compris après le filtre « Délai écoulé » (la première ligne est sélectionnée automatiquement).
- Boutons **Ouvrir le PDF** et **Voir l'original** ; double-clic sur une ligne pour ouvrir le document dans le lecteur PDF par défaut.
- La sélection est conservée après un recalcul ou un changement de filtre ; « Ouvrir le dossier » reste disponible.

## Version 10.3 (15/12/2026) : rangements et règles de conservation personnelles
- **Rangements** (page Rangements) : ajouter, **renommer** (les documents et les styles suivent), supprimer si vide ; le nombre de documents est affiché. Double-clic pour renommer.
- **Règle de conservation d'un rangement** : sélectionnez un rangement puis « ⚖ Règle de conservation du rangement... » pour appliquer une même règle à tous ses documents (ou seulement à ceux qui n'en ont pas). Utile pour « Licences », « Contrats »...
- **Règle personnelle en un clic** : dans la fenêtre de rangement ou de conservation, le bouton **＋** à côté de la liste des règles crée une règle sur mesure. Exemple pour une licence de 1 an : nom « Licence », mots-clés « licence, abonnement », mode « X ans à partir de la date du document », 1 an. Elle est ensuite proposée partout et détectée automatiquement sur les prochains imports.
- Les règles personnelles sont modifiables et supprimables dans « Durées de conservation > Règles (modifiables) » ; elles sont enregistrées dans `Data\Config\conservation_perso.json`.

## Version 10.2 (15/12/2026) : enregistrer un e-mail sans connecter la boîte
- Tableau de bord : **✉ Enregistrer un e-mail** (ou glissez des fichiers `.eml` / `.msg` sur la zone d'import).
- **Fichier** : Gmail (⋮ > Télécharger le message), Thunderbird (glisser le message sur le Bureau, ou Fichier > Enregistrer sous), autre client : `.eml`. Outlook : glisser le message sur le Bureau donne un `.msg` ; il demande le paquet optionnel `extract-msg` (`pip install extract-msg` avant de compiler) ; sinon Imprimer > Microsoft Print to PDF puis importer le PDF.
- **Copier-coller** : webmail sans export, collez De / À / Date / Objet et le texte du message.
- Archiveo fabrique un **PDF lisible** (en-têtes, liste des pièces jointes, texte ; page de garde « Message électronique archivé par Archiveo »), **incorpore le fichier d'origine** dans le PDF, et le range comme un document normal (nom « AAAA-MM-JJ E-mail - Objet », date lue dans le message, règles de conservation, recherche plein texte). Une règle d'import ajoute l'étiquette « E-mail ».
- Option : les **pièces jointes PDF et images** deviennent des documents séparés, classés à leur tour (rien n'est lu dans votre messagerie ; aucun mot de passe).
- Nouveaux documents `.msg` : seulement si `extract-msg` est installé ; sinon un message l'explique.

## Version 10.1 (15/12/2026) : corriger soi-même les durées de conservation
- **Relevés de compte** : vérifié le 15/12/2026 sur Service-Public.gouv.fr : 5 ans à partir de la date de l'opération ; les 13 mois ne concernent que la contestation d'un débit frauduleux. La détection est durcie : un document typé « relevé » / « relevé de compte » / « relevé bancaire » (ou « fiche de paie ») garde sa règle même si une ligne cite une taxe foncière ou un impôt, sauf si son TITRE désigne autre chose.
- **Règles modifiables** (page Durées de conservation > onglet « Règles (modifiables) ») : si une durée vous semble fausse, double-cliquez sur la règle (ou « Modifier la durée ») : mode de calcul, années, jours, événement de départ, mots-clés de détection. Le statut passe à « ✎ Modifiée » (l'original reste affiché) ; « ↺ Rétablir la valeur officielle » revient en arrière à tout moment. « ＋ Règle personnelle » crée vos propres types de documents. Le nombre de documents concernés est indiqué.
- **Après une modification** : Archiveo propose de recalculer la date des documents qui utilisent la règle. **« ↶ Annuler le dernier recalcul »** restaure les anciennes valeurs (règle, date, note) de tous les documents touchés.
- **Document par document** : « Définir l'événement / changer la règle » permet maintenant de **fixer soi-même la date de fin** ; cette date n'est plus jamais modifiée par un recalcul. Une colonne « Origine » indique : Automatique / Règle choisie / Date fixée à la main. Une règle choisie dans la fenêtre de rangement est aussi protégée.
- Les modifications sont enregistrées dans `Data\Config\conservation_perso.json` (incluses dans les sauvegardes) et tracées dans l'historique.

## Version 10.0 (13/12/2026)
- **Recherche par phrase** (page Documents, case « 🧠 Comprendre les phrases ») : « factures EDF 2024 supérieures à 100 € », « fiches de paie mars 2025 », « relevé bancaire entre 500 et 1000 », « documents Clio qui expirent bientôt », « factures ce mois », « mois dernier », « l'an dernier ». Types, rangements, étiquettes, sujets, années, mois, valeurs et états sont reconnus ; le reste du texte est cherché dans le contenu. La ligne « Compris : ... » indique ce qui a été interprété ; vos listes déroulantes restent prioritaires ; décochez la case pour la recherche plein texte classique. Les vues enregistrées gardent aussi les bornes de valeur.
- **« Plus tard »** : dans la fenêtre « Style proche » et dans l'assistant « Nouveau style », le bouton « Plus tard » met le document en attente sans apprendre de style, sans bloquer l'import. Le bouton **▶ Reprendre le classement en attente** (page Documents) relance l'analyse et le rangement de tous les documents en attente.
- **Échéances automatiques** : un champ date (ou un champ nommé « échéance, fin de..., expiration, validité, garantie, renouvellement... ») renseigné sur un document qui a un sujet crée l'échéance correspondante du sujet (alerte au démarrage, 30 jours avant).
- **Reconnaissance sur les pages suivantes** : poids porté à 25 % du score pour les styles appris depuis la 9.8 ; chaque confirmation « même style » enrichit les empreintes des pages suivantes (jusqu'à 24).
- **Zones qui se corrigent** : si vous corrigez la valeur finale, le numéro ou l'émetteur lu par un style connu, et que la valeur corrigée existe à un seul endroit du document, Archiveo propose de déplacer la zone du style à cet endroit (page comprise, y compris « dernière page »). Rien n'est modifié sans votre accord.
- **Tests sur vos documents** : placez dans un dossier (ex. Corpus) 10 à 30 PDF représentatifs ; « Outils et diagnostic > Tests sur mes documents » (ou `tester_corpus.bat`) analyse chaque PDF, crée `attendu.json` au premier passage (à relire), puis signale toute différence (type, émetteur, numéro, valeur, date, rangement, règle, statut) après chaque nouvelle version. Rapport dans `rapport.txt`.
- Non inclus : import depuis le téléphone, mise à jour automatique par cloud. La signature reste à faire avec votre certificat (`signer_programme.bat`).

## Version 9.8 (13/12/2026) : solidité, lots, protection, exploitation
**Numéro de version** : visible dans le titre de la fenêtre, en bas du menu, dans « Outils et diagnostic > À propos » (avec la date de compilation, Python, PyMuPDF, dossier des données, historique complet et bouton « Copier le numéro de version »), et dans le nom du ZIP.
- **Solidité** : « Test complet (PDF d'exemple) » (création, lecture, analyse, OCR, instantané, chiffrement) ; « Copier le rapport d'erreur » (diagnostic + dernières lignes du journal) ; **instantané automatique de la base** avant recalcul des durées, règles sur l'existant, suppression et modification en lot (dossier Data\Sauvegardes\_Instantanes, 10 conservés).
- **Lots** : bouton « ✂ Découper un lot » (tableau de bord) : une pile de pages numérisées est découpée en documents (pages blanches = séparateurs, début proposé quand une page ressemble à la première page d'un style connu, corrections à la main), puis importée. Les styles appris mémorisent aussi l'allure des pages suivantes (15 % du score de reconnaissance, seulement pour les nouveaux styles).
- **Protection** : sauvegarde **chiffrée** par mot de passe (AES-256-GCM, jamais enregistré) ; **copie automatique** vers un second dossier (disque externe, OneDrive, Google Drive) ; **code de verrouillage** au démarrage.
- **Exploitation** : onglet Montants (par émetteur et par année, graphique) ; onglet Doublons (recherche, sélection des plus récents, suppression) ; « 📦 Exporter le dossier » d'un sujet (PDF + index + échéances).
- **Distribution** : `signer_programme.bat` signe l'application et l'installateur avec VOTRE certificat de signature de code (à acheter auprès d'une autorité de certification ; sans signature, Windows peut afficher SmartScreen).
- Nouvelle dépendance : `cryptography` (déjà dans requirements.txt).

## Correctif 9.7.1 : aperçu à la question « même style ? »
- La question « Ce document ressemble au style X à NN % : est-ce le même style ? » s'affiche maintenant dans une fenêtre avec **l'aperçu du document** (toutes les pages, zoom, version nettoyée ou originale d'un scan), le nom du fichier, le rang dans l'import (2/5), le type, l'émetteur, le rangement et le **logo mémorisé** du style, ainsi que le détail du calcul. Boutons « Oui, même style » / « Non, nouveau style ».

## Nouveauté 9.7 : zones libres
- **Assistant « Nouveau style »** : après les 8 étapes classiques, une étape **Zones libres** permet d'ajouter autant de zones que vous voulez (n° de contrat, plaque, référence client...). Vous tapez le nom, choisissez le rôle, puis tracez la zone sur n'importe quelle page.
- **Éditeur manuel** : première entrée de la liste « ✚ Zone libre (je choisis le nom) », avec le même choix de rôle.
- **Deux rôles** : « Lire une information » (la valeur lue à chaque import est proposée dans la fenêtre de rangement, enregistrée dans le champ personnalisé du même nom, donc recherchable et visible dans Détails) ou « Mot repère » (le texte lu dans la zone est ajouté aux mots qui identifient le style).
- Tout est conservé avec le style : les prochains documents du même style remplissent automatiquement ces champs.

## Nouveauté 9.6 : apprendre un style sur toutes les pages
- Dans l'assistant « Nouveau style de document » comme dans l'éditeur manuel, une barre **◀ Page précédente / Page suivante ▶** permet de parcourir les pages 2, 3... du document. Chaque zone (émetteur, numéro, date, valeur finale, client, IBAN...) peut être tracée sur n'importe quelle page.
- Case **« Cette zone est toujours sur la dernière page »** (cochée par défaut sur la dernière page) : la valeur finale est alors lue sur la dernière page de chaque document, qu'il ait 2 ou 5 pages.
- Les zones sont relues à la bonne page à chaque import ; une zone dont la page n'existe pas dans un document plus court est simplement ignorée. Les styles déjà appris restent valables (zones sur la page 1).
- La reconnaissance du style (logo, mise en page, étiquettes fixes) se fait toujours sur la **première page** : les autres pages servent à lire les valeurs.

## Correctif 9.5.1
- Bouton **🗑 Supprimer le document** (page Documents, sélection multiple possible) : « Tout supprimer » efface la fiche et les fichiers (PDF, original du scan, versions) ; « Retirer de la liste seulement » garde les fichiers. Avertissement si un document est encore dans sa durée de conservation légale. Les fichiers situés hors de la bibliothèque d'Archiveo ne sont jamais effacés. Action tracée dans l'historique.

## Nouveautés 9.5 : organiser comme les grandes GED, en local
Menu **Étiquettes, sujets, règles** (nouvelle page à onglets) et refonte de la page Documents.
- **Étiquettes** : plusieurs par document, en plus du rangement. Colonne « Étiquettes » dans la liste, filtre et recherche plein texte incluant les étiquettes.
- **Champs personnalisés** : n° de contrat, plaque, n° de série... (texte, nombre, date). Recherchables.
- **Vues enregistrées** : réglez les filtres (rangement, type, année, étiquette, sujet, conservation...) puis « ★ Enregistrer cette vue » : un bouton apparaît dans le menu de gauche.
- **Sujets et échéances** : un véhicule, un logement, un contrat... avec ses documents et ses échéances (assurance, contrôle technique, garantie). Avertissement au démarrage pour les échéances des 30 prochains jours.
- **Règles d'import** : « si l'émetteur contient Free : étiquette Internet, sujet Box ». S'appliquent à chaque import, et aux documents existants sur demande.
- **Étiquettes apprises** : si au moins 2 documents d'un émetteur portent la même étiquette (60 % ou plus), elle est ajoutée aux suivants. Désactivable.
- **Détails / étiquettes**, **Modifier en lot** (étiquettes, sujet, rangement, champ) sur une sélection multiple.
- **Versions** : une copie du PDF est gardée avant chaque retouche ; restauration depuis « Détails > Versions ». Stockées dans Data\Originaux\_Versions (donc incluses dans les sauvegardes).
- **Courriel** : récupère les PDF en pièce jointe (IMAP, lecture seule). Mot de passe jamais enregistré.
- **Historique** : journal des imports, déplacements, retouches, exports, modifications.
- Tout reste local : aucune donnée ne quitte l'ordinateur, sauf la connexion à votre messagerie si vous utilisez l'import par courriel.

## Correctif 9.4.1 : durées de conservation
- **Cause trouvée** : la table officielle (relevé de compte = 5 ans à partir de l'opération) était correcte, mais la détection de la règle choisissait le plus long mot-clé trouvé n'importe où dans le texte. Un relevé listant par exemple « taxe foncière » ou « impôt sur le revenu » était classé dans l'impôt correspondant, avec une échéance au 31 décembre de l'année suivante, soit environ 13 mois.
- **Correction** : un mot du titre ou du haut du document (700 premiers caractères) l'emporte maintenant sur un mot cité plus bas ; le type du document (relevé bancaire, facture, fiche de paie...) sert de repli. Mots-clés ajoutés pour les relevés (relevé de comptes, extrait de compte...).
- **Vos documents existants** : page Durées de conservation > « Recalculer toutes les durées... » (proposé aussi automatiquement au premier lancement). Les règles choisies à la main sont conservées, aucune suppression.
- Table recontrôlée entrée par entrée contre la page Service-Public (13/12/2026) : aucune autre durée à corriger.

## Nouveautés 9.4
- **Outils et diagnostic** (menu OUTILS) : contrôle en un clic de PyMuPDF, Pillow, NumPy, OCR (IA et Tesseract), droits d'écriture, espace disque, intégrité de la base, documents dont le fichier a disparu. « Copier le rapport » le place dans le presse-papiers pour me l'envoyer.
- **Dossier surveillé** : les nouveaux PDF déposés dans un dossier choisi sont importés et classés automatiquement (toutes les 30 s, sans ouvrir de fenêtre si une autre est déjà ouverte). Les fichiers ne sont ni déplacés ni supprimés ; les doublons sont ignorés.
- **Échéances** : au démarrage (une fois par jour), avertissement des documents dont le délai de conservation est écoulé ou expire dans 6 mois.
- **Dossier justificatif** : sélectionnez plusieurs documents (Ctrl/Maj + clic) puis « Exporter la sélection » : un PDF unique avec signets, ou un ZIP des fichiers avec un index.
- **Export Excel** : « Exporter la liste (Excel) » enregistre la liste affichée en CSV, plus un second fichier de totaux par émetteur et par année.
- Pas encore inclus (prévus ensuite) : découpage automatique d'une pile de pages en documents, sauvegarde chiffrée par mot de passe, questions en langage naturel, signature du programme.

## Nouveauté 9.3 : aperçu avant / après partout
- **Atelier scan** : case « Avant / Après côte à côte » (activée par défaut) : l'original à gauche, le résultat des réglages à droite, défilement et zoom (Ctrl + molette) synchronisés ; les modifications se voient en direct.
- **Fenêtre Scanner**, onglet « Pages numérisées (avant / après) » : pour chaque page, le scan brut et le résultat de la retouche automatique choisie, avec l'avertissement « page blanche : elle sera supprimée ». Le choix du préréglage met l'aperçu à jour immédiatement.
- **Fenêtre de rangement et page Documents** : si le document a été nettoyé ou retouché, une liste permet d'afficher la version archivée, l'original, ou **les deux côte à côte** (pages synchronisées).
- L'onglet « Aperçu et zone » du scanner montre le scan brut : le cadre se trace sur la géométrie réelle de la vitre. Luminosité, contraste et seuil sont appliqués par le scanner lui-même : leur effet se voit sur la page numérisée.

## Nouveautés 9.2 : numérisation entièrement réglable + OCR par IA à la numérisation
La fenêtre **🖨 Scanner** a trois onglets de réglages :
- **Numérisation** : alimentation (vitre, chargeur, recto-verso), couleur / gris / noir et blanc, type de document (texte, texte et images, photo), **résolution libre de 50 à 1200 dpi**, format (A4, A5, A3, Lettre, Légal, automatique, **personnalisé en mm**), nombre de pages maximum du chargeur.
- **Image et zone** : luminosité, contraste, seuil du noir (adaptés à la plage de chaque scanner), **aperçu de la vitre puis cadre tracé à la souris** pour ne numériser que la zone voulue, ou zone personnalisée (largeur, hauteur, décalages).
- **Traitement et OCR** : retouche automatique appliquée à chaque page (préréglages de l'atelier, y compris les vôtres), **suppression des pages blanches**, qualité JPEG, nom du document, **OCR au moment du scan : IA (RapidOCR), Tesseract, automatique ou aucun**, **précision de l'IA** (standard / précise / maximale), ouverture de l'atelier avant l'import.
Le PDF brut est toujours conservé comme original (Data\Originaux) ; le PDF traité (net, avec texte invisible) est celui qui est archivé. La précision de l'IA se règle aussi dans ⚙ Paramètres : « Précise » utilise le modèle de détection serveur, « Maximale » essaie les modèles PP-OCRv6 si votre version de RapidOCR les propose, et retombe sur la configuration précédente sinon ; l'IA actuellement chargée est indiquée dans les Paramètres. Les gros modèles sont téléchargés au premier usage (Internet requis).

## Nouveauté 9.1 : numériser depuis l'imprimante multifonction
Bouton **🖨 Scanner** (barre du haut et tableau de bord) :
- **Détection automatique** des scanners : pilotes Windows (**WIA**, USB ou réseau) et imprimantes réseau **AirScan / eSCL** (HP, Brother, Canon, Epson, Samsung/Xerox récents...), sans pilote.
- Si l'imprimante n'apparaît pas : **« + Adresse réseau »** (adresse IP de l'imprimante, par exemple 192.168.1.20) ; elle est mémorisée.
- Alimentation : **vitre** (page par page, avec « poser une autre page ? »), **chargeur automatique (ADF)** jusqu'à chargeur vide, **recto-verso**. Couleur / gris / noir et blanc, 150 à 600 dpi, format A4 / A5 / Lettre / Légal / automatique.
- Secours : **« Utiliser la fenêtre du pilote (WIA) »** ouvre l'interface du constructeur.
- Pages en miniatures (supprimer, réordonner), assemblées en un PDF ; option **retouche dans l'atelier scan** avant l'import ; puis classement normal (styles, OCR IA, archivage nettoyé + original conservé).
- Diagnostic : `Archiveo.log`. Un scanner réseau doit être sur le même réseau local ; certains modèles exigent d'activer « AirScan / eSCL » ou « Numérisation vers ordinateur » dans le menu web de l'imprimante.

## Nouveautés 9.0
- **Aperçu permanent** : la fenêtre « Où ranger ce document ? » affiche le PDF à gauche (pages, zoom) pendant toute la saisie ; la page Documents a aussi un panneau d'aperçu.
- **Atelier scan** (« Importer + retoucher », « Retoucher le scan... », ou « Retoucher... » sur un document déjà classé) avec aperçu en direct : luminosité, contraste, gamma, niveaux automatiques, uniformisation du fond (jaunissement, taches), netteté, réduction du bruit (0-3), redressement automatique + inclinaison manuelle, rotation 90°, effacement des bords noirs, recadrage automatique ou cadre tracé à la souris (par page ou pour toutes), modes couleur / gris / noir et blanc adaptatif / noir et blanc à seuil fixe, résolution 200-400 dpi, qualité JPEG, préréglages intégrés et personnels, réglage automatique, « voir l'original ».
- **OCR par IA** : RapidOCR (modèles PP-OCRv5 latin = français, ONNX Runtime, hors ligne après préparation). Choix dans Paramètres : Automatique (IA puis Tesseract), IA seule, Tesseract seul. En cas d'échec de l'IA, bascule automatique sur Tesseract.
- **Très joli scan + OCR** : à l'archivage, un scan est enregistré nettoyé (redressé, fond uniforme, JPEG léger) avec **texte invisible consultable/recherchable** ; l'original est conservé dans `Data\Originaux` (bouton « Voir l'original »). Désactivable dans Paramètres.
- **Sauvegarde** (page 💾) : un ZIP contenant la base (copie cohérente), les réglages, tous les documents classés et les originaux ; dossier au choix (défaut : Documents\Archiveo_Sauvegardes), nombre de copies conservées, rappel au démarrage si la dernière sauvegarde est trop ancienne, **restauration** avec sauvegarde de sécurité automatique avant.

## Reconnaissance des styles
90 % et plus : automatique ; 65 à 90 % : confirmation (« Oui, même style » affine le style) ; en dessous : assistant. Titre, rangement, organisation, type, client et règle de conservation sont repris du dernier classement du style.

## Mode vieux scans (automatique)
Lecture brute -> si insuffisant : orientation, fond, contraste, redressement, relecture -> noir et blanc adaptatif. Qualité < 30 % : file « Scans à vérifier ». Outils : `tester_un_scan.bat`, `tester_un_style.bat`.

## Durées de conservation (Service-Public.gouv.fr)
76 règles, page vérifiée le 18/11/2026. Archiveo ne supprime jamais rien.

## Mises à jour
`update.json` (https:// ou dossier), SHA-256, sauvegarde automatique, `Data\` intact. Publier : `build_exe.bat` puis `creer_mise_a_jour.bat`.

## Limites
- Non testé sur Windows avec les vraies bibliothèques (PyMuPDF, Qt, RapidOCR) : en cas de problème, envoyez `Archiveo.log` et le message exact.
- Les modèles IA sont téléchargés à la compilation (ou au premier usage si absents) ; l'IA lit mieux le texte imprimé que le manuscrit.
- La restauration remet les fichiers de la sauvegarde ; les fichiers plus récents absents de la sauvegarde sont conservés. Une sauvegarde laissée sur le même disque ne protège pas d'une panne du disque.
- Exe/Setup non signés : SmartScreen possible.
