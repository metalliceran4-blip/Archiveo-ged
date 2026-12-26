# Journal des versions
Numérotation : la version précédemment nommée 2.6.0 est désormais la 8.7 ; les versions suivantes continuent à partir de 8.7.
## 13.10 (26/12/2026)
- Destinataires : fenêtre de gestion (graphies, suggestions de regroupement, fusion / renommage avec déplacement des fiches de paie, mémorisation des alias pour les prochains imports).
## 13.9 (26/12/2026)
- Mises à jour : Archiveo choisit la plus haute version publiée (liste des releases GitHub) au lieu de suivre le drapeau « Latest » ; « Latest » est forcé et revérifié à chaque publication directe ; le diagnostic signale un drapeau « Latest » périmé.
## 13.8 (26/12/2026)
- Mises à jour : la fenêtre et le diagnostic affichent la version annoncée en ligne par update.json et la comparent à la version installée (plus de faux « à jour » quand la version en ligne est plus ancienne).
## 13.7 (26/12/2026)
- Fiches de paie rangées par destinataire puis année (variantes de nom regroupées, destinataire relu dans le texte, « Sans destinataire » sinon) ; migration des documents existants avec journal et annulation ; le fichier suit la correction du client.
## 13.6 (26/12/2026)
- Publication directe depuis le PC (paquet de mise à jour, installateur, release GitHub, vérification de update.json) sans attendre GitHub Actions ; la compilation GitHub ne remplace plus une release déjà publiée.
## 13.5 (26/12/2026)
- Classement par année uniquement (Rangement / Année) ; migration de la bibliothèque existante avec journal et annulation ; dossiers vides supprimés ; un fichier suit la correction de sa date.
## 13.4 (26/12/2026)
- Interface : fenêtres bornées à l'écran disponible, formulaires à lignes repliées, champ « Valeur finale » toujours lisible, boutons « Sur le PDF » compacts.
## 13.3 (25/12/2026)
- Installation de la mise à jour fiabilisée : fermeture forcée si besoin, attente par PID, nouvelles tentatives sur fichiers verrouillés, restauration en cas d'échec, contrôles préalables, journal détaillé, échec signalé au redémarrage, bouton Page des versions.
## 13.2 (25/12/2026)
- Doublons à quatre niveaux (identique, très probable, possible) : fichier, contenu, numéro d'émetteur, texte et mise en page ; garde-fous sur montants et numéros ; doublons identiques ignorés à l'import avec le document correspondant indiqué ; onglet Doublons par niveau avec raisons ; recalcul des empreintes des documents déjà archivés.
## 13.1 (24/12/2026)
- Mises à jour : diagnostic ciblé sur le workflow de publication (absent, jamais démarré, en cours, échec avec nom de l'étape, publication ignorée) ; autorisation GitHub « workflow » demandée à la connexion ; vérification que « Publier une version » existe ; Python 3.12 imposé à la compilation GitHub (ARCHIVEO_PY).
## 13.0 (24/12/2026)
- Contrôle de fiabilité de la lecture (taux d'accord par champ, écarts, CSV) ; alertes intelligentes (montant inhabituel, document manquant) ; total des valeurs sous la recherche ; import depuis le téléphone (serveur local) ; lecture exacte des factures Factur-X.
- Interface épurée : barre latérale à 6 entrées (reste sous « Plus »), barre du haut réduite (thème et rappels dans Paramètres), tableau de bord à 3 boutons, bloc « À surveiller » masqué s'il est vide, boutons des documents regroupés, filtres secondaires repliés.
## 12.12 (24/12/2026)
- Mises à jour : message clair pour l'erreur 404, bouton Diagnostic (dépôt privé, aucune release, release sans update.json, compilation GitHub en cours ou échouée), dépôt forcé en public, sonde finale de update.json dans le fichier tout automatique.
## 12.11 (24/12/2026)
- ARCHIVEO_TOUT_AUTOMATIQUE.bat : un seul fichier pour le compte GitHub, le dépôt, la publication, l'installateur local et le suivi de la compilation GitHub, avec journal complet (Journal_Automatique). Remplace github_setup.bat et publier.bat.
## 12.10 (24/12/2026)
- Mises à jour de A à Z : script d'installation corrigé (exclusion de Data seulement à la racine), adresse écrite par build_exe.bat, message après mise à jour avec les nouveautés, retour à la version précédente.
## 12.9 (24/12/2026)
- Mises à jour : vérification à chaque démarrage (plus de limite de 30 minutes), résultat toujours affiché (barre d'état, journal, fenêtre Mises à jour), invitation à configurer l'adresse si absente, saisie simplifiée « VOUS/Archiveo », adresse intégrée à toute compilation (assets/update_url.txt versionné).
## 12.8 (24/12/2026)
- Bulletins de paie : le net à payer est lu à la place du brut (lecture des valeurs en colonnes, intitulés « Net à payer / à percevoir / à verser » prioritaires, brut / imposable / cotisations écartés, « Net payé » proposé en alternative). Même correction pour les factures en colonnes.
## 12.7 (24/12/2026)
- Le logiciel s'appelle Archiveo (nom, installateur, raccourcis, documentation, dépôt).
- Hébergement et publication GitHub sans question : github_setup.bat (Git, GitHub CLI, connexion, dépôt public Archiveo, permissions, page de téléchargement) et publier.bat (numéro de version augmenté automatiquement si besoin) ; page publique générée à chaque release ; 24 tests automatiques.
## 12.6 (24/12/2026)
- Mise à jour proposée au démarrage (installer maintenant / plus tard / ignorer cette version), adresse GitHub intégrée à la compilation.
- Publication GitHub automatique de A à Z : tests, compilation, installateur, update.json avec SHA-256, release ; scripts github_setup.bat et publier.bat ; tests automatiques.
## 12.5 (24/12/2026)
- Importer et retoucher en lot : fichiers ou dossier, réglages choisis une seule fois dans l'atelier scan (aperçu sur n'importe quel fichier du lot) et appliqués à tous, progression, échecs isolés.
## 12.4 (21/12/2026)
- Reconnaissance : numéro et émetteur apprennent des corrections ; quasi-doublons (même document numérisé à des qualités différentes) ; découpage de lot par feuilles intercalaires Archiveo ou pages blanches.
- Numérisation : profils mémorisés, alerte « renumériser ? » à l'import avec réglages conseillés, découpage du lot avant import.
- Échéances : rappels détectés dans les documents (échéance, renouvellement, expiration...), tableau de bord à 90 jours, notification Windows, export calendrier .ics.
## 12.3 (20/12/2026)
- Numérisation : calibrage automatique (aperçu couleur, analyse du document, réglages proposés puis validation ou correction, annulation possible), page d'essai pour le chargeur, analyse de la page numérisée avec retouche conseillée et ouverture de l'atelier si le document est dégradé.
## 12.2 (20/12/2026)
- Valeur finale et client : lecture tolérante des vieux scans, client reconnu sans zone (libellés, civilités, adresse, clients connus), sélection sur le PDF, libellés appris / écartés, corrections et relectures (menus « Corriger » et « Relire »), page Apprentissage par champ, seconde lecture ciblée étendue.
## 12.1 (20/12/2026)
- Vieux scans : lecture tolérante des dates abîmées (chiffres / lettres confondus, chiffres séparés, virgules, barres lues « l », mois mal lus), dates acceptées dès 1950, seconde lecture ciblée (zoom, contraste, noir et blanc) des lignes de date quand la date est absente ou incertaine.
## 12.0 (20/12/2026)
- Resélection de la date par un rectangle sur le PDF (import et documents classés), mémorisation optionnelle de la zone « date » du style.
- Recherche plein texte FTS5 + index SQL, listes légères et fluides (temporisation, limite d'affichage), doublons écartés avant l'OCR, mémoire de lecture bornée, « Optimiser la base », temps de démarrage au journal.
- Regroupe 10.10.1 (correctif alt_row), 10.10.2 (dates d'impression / import écartées, « Relire les dates »), 10.11 (libellés de date appris, diagnostic `tester_champs.bat`) et 10.12 (correction de date, apprentissage positif et négatif, page « Apprentissage »).
## 10.10 (19/12/2026)
- Extraction du texte entièrement refaite : dates (contexte, OCR, fin de période), émetteurs (connus, mentions légales, domaines), numéros, valeurs (priorités), types de documents ; propositions alternatives dans la fenêtre de rangement ; émetteur rattaché au style et appris ; repli sur le texte quand une zone de style est illisible.
## 10.9 (19/12/2026)
- Score « texte habituel du style » (indépendant du cadrage du scan) ; liste classée des styles candidats pour chaque document ; redirection d'un style inconnu vers un style connu (fenêtre de choix, bouton dans l'assistant, réglage) ; « Appliquer un style » sur les documents déjà classés ; candidat refusé non reproposé.
## 10.8 (19/12/2026)
- Changement de l'emplacement des données (déplacer ou copier, vérification avant bascule, redémarrage), reprise d'un dossier existant, emplacement mémorisé hors du dossier du programme, alerte si le disque est absent, réparation automatique des chemins.
## 10.7 (16/12/2026)
- Correctif WinError 32 (fichier utilisé par un autre processus) lors du classement des documents en attente : aperçu sans verrou, fermeture des aperçus avant déplacement / suppression, nouvelles tentatives, suppression différée au prochain démarrage, message clair si un lecteur PDF garde le fichier ouvert.
## 10.6 (16/12/2026)
- Sélection multiple (Ctrl / Maj) dans la page des durées de conservation et suppression groupée avec confirmation, instantané et avertissement de délai.
## 10.5 (16/12/2026)
- Suppression d'un document directement depuis la page des durées de conservation (confirmation, avertissement de délai, tout supprimer ou retirer de la liste, instantané).
## 10.4 (16/12/2026)
- Aperçu PDF dans la page des durées de conservation (liste + aperçu), sélection automatique au filtre « Délai écoulé », boutons Ouvrir le PDF / Voir l'original, double-clic pour ouvrir.
## 10.3 (15/12/2026)
- Rangements : renommage (documents et styles suivis), compteur de documents, suppression si vide.
- Application d'une règle de conservation à tout un rangement (tous les documents ou seulement ceux sans règle).
- Création rapide d'une règle personnelle depuis les fenêtres de rangement / conservation (bouton +), ex. licence de 1 an.
## 10.2 (15/12/2026)
- Enregistrement d'un e-mail sans connexion à la boîte : .eml / .msg (glisser-déposer ou bouton), texte copié-collé ; PDF lisible avec fichier d'origine incorporé ; pièces jointes PDF/images importées séparément ; étiquette automatique « E-mail ».
## 10.1 (15/12/2026)
- Règles de conservation modifiables (durée, mode, mots-clés), rétablissement de la valeur officielle, règles personnelles ; recalcul proposé après modification et annulable.
- Date de fin de conservation fixable à la main par document (protégée des recalculs) ; colonne « Origine ».
- Détection des relevés de compte / fiches de paie durcie (le type du document prime sur une ligne citant un autre mot-clé).
## 10.0 (13/12/2026)
- Recherche par phrase (types, rangements, étiquettes, sujets, années, mois, bornes de valeur, états).
- Bouton « Plus tard » (style proche / nouveau style) et reprise du classement en attente.
- Échéances créées automatiquement depuis les champs dates ; pages suivantes renforcées (25 %) ; correction proposée des zones de style.
- Tests de non-régression sur vos documents (Corpus, attendu.json, tester_corpus.bat).
## 9.8 (13/12/2026)
- Numéro de version et date de compilation visibles (À propos), historique intégré, copie du numéro.
- Test complet, rapport d'erreur, instantanés automatiques de la base avant opérations en masse.
- Découpage d'un lot de pages en documents ; mémorisation des pages suivantes d'un style.
- Sauvegarde chiffrée AES-256, copie automatique vers un dossier miroir, code de verrouillage.
- Montants par émetteur/année, détection et suppression des doublons, export du dossier d'un sujet.
- signer_programme.bat (signature avec votre certificat).
## 9.7.1
- Fenêtre « Style proche » avec aperçu du document, logo et détails du style mémorisé (remplace la simple boîte de question).
## 9.7
- Zones libres (assistant et éditeur manuel) : champs personnalisés lus à l'import ou mots repères pour reconnaître un style ; copie automatique vers les champs personnalisés.
## 9.6
- Apprentissage d'un style sur toutes les pages (assistant et éditeur manuel) : navigation entre les pages, zone par page, option « dernière page ». Colonne page ajoutée aux zones (migration automatique).
## 9.5.1
- Retour du bouton « Supprimer le document » (avec choix : tout supprimer / retirer de la liste, alerte de conservation légale, sélection multiple).
## 9.5
- Étiquettes, champs personnalisés, vues enregistrées (menu latéral), sujets avec échéances et alertes, règles d'import, étiquettes apprises par émetteur, modification en lot, versions avant retouche, import des pièces jointes d'e-mails (IMAP), historique des actions.
## 9.4.1
- Correction de la détection de la règle de conservation (titre et en-tête prioritaires) : un relevé de compte n'est plus classé en impôts locaux / impôt sur le revenu à cause d'une ligne de prélèvement. Bouton « Recalculer toutes les durées ». Règles choisies à la main protégées. Mots-clés des relevés enrichis.
## 9.4
- Nouveau : page Outils et diagnostic, dossier surveillé, alertes d'échéances, export du dossier justificatif (PDF à signets ou ZIP), export CSV Excel avec totaux par émetteur/année.
## 9.3.2
- Correction : erreur « in method 'fz_pixmap_xres_set', argument 2 of type 'int' » en sélectionnant un document (aperçu) : PyMuPDF exige une résolution entière ; toutes les résolutions d'aperçu et de rendu sont maintenant arrondies.
## 9.3.1
- Correction : erreur « 'NoneType' object has no attribute 'clear' » à l'ouverture de l'atelier scan (Avant / Après) et des pages numérisées : la scène graphique était détruite par Qt faute de référence conservée.
## 9.3
- Aperçu avant / après : atelier scan (côte à côte synchronisé), pages numérisées (retouche automatique + page blanche), fenêtre de rangement et page Documents (archivé / original / avant-après).
## 9.2
- Numérisation : résolution libre (50-1200 dpi), format personnalisé, zone tracée sur un aperçu de la vitre, luminosité / contraste / seuil, type de document, pages max du chargeur, suppression des pages blanches, retouche automatique par préréglage, qualité JPEG, nom du document.
- OCR à la numérisation (IA, Tesseract, automatique, aucun) avec PDF brut conservé comme original.
- Précision de l'IA réglable (standard / précise / maximale) avec repli automatique ; réglage dans Paramètres.
## 9.1
- Numérisation depuis une imprimante multifonction : WIA (vitre, chargeur, recto-verso) et eSCL / AirScan réseau (détection automatique ou adresse IP), fenêtre native du pilote en secours, pages en miniatures, retouche avant import.
## 9.0
- Aperçu PDF permanent (fenêtre de rangement, page Documents).
- Atelier scan : tous les réglages de retouche (contraste, luminosité, gamma, fond, netteté, bruit, redressement, rotation, recadrage, noir et blanc) avec aperçu en direct, préréglages, import + retouche, retouche d'un document déjà classé.
- OCR par IA (RapidOCR / PP-OCRv5 latin) avec repli sur Tesseract ; archivage du scan nettoyé + texte consultable, original conservé (Data\Originaux).
- Sauvegarde et restauration (ZIP), rappel automatique, copies conservées.
- Numéro de version : 9.0.
## 8.9
- La règle de conservation légale est aussi reprise du dernier classement du style (y compris « aucune règle » si vous l'avez choisi).
## 8.8
- Style reconnu : titre, rangement, organisation, type et client repris du dernier classement de ce style (mémorisé à chaque « Classer ici »).
## 8.7
- Reconnaissance de style exigeante : reconnaissance automatique à 90 % et plus (seuil de confirmation 65 %), réglable (Stricte 90 / Standard 80 / Souple 70).
- Nouveau score : étiquettes fixes + position, logo, mises en page multiples, mots repères ; détail affiché.
- Apprentissage continu : « Oui, même style » affine le style (retire le contenu variable) ; compteur de confirmations dans « Styles connus ».
- Boutons de confirmation en français ; outil tester_un_style.bat ; base migrée automatiquement.
## 2.5.0
- Mode vieux scans, francs -> euros, file « Scans à vérifier », paramètres.
## 2.4.0 et antérieures
- OCR français intégré, installateur Windows, conservation légale, mises à jour, détection de style, détourage, journal, arborescence Data.
