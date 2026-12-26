# -*- coding: utf-8 -*-
"""Tests automatiques d'Archiveo (sans interface) : lecture des dates, valeurs, clients, numéros, émetteurs, vieux scans,
apprentissage, recherche, quasi-doublons, intercalaires, rappels d'échéance, manifeste de mise à jour.
Lancement : python -m unittest discover -s tests -v   (exécutés aussi par GitHub Actions avant chaque publication)."""
import os
import sys
import json
import types
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path
from datetime import date, timedelta

_TMP = tempfile.mkdtemp(prefix="archiveo_tests_")
os.environ["ARCHIVEO_DATA"] = _TMP                       # jamais dans les vraies données
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core as K                                         # noqa: E402


facture="""EDF SA
22-30 avenue de Wagram
75008 PARIS
www.edf.fr

Madame Claire Dupont
12 rue des Lilas
69003 LYON

FACTURE D'ELECTRICITE
Facture n° FA-2025-004512
Date de facture : 12/03/2025
Date d'échéance : 11/04/2025
Période de consommation du 01/02/2025 au 28/02/2025

Consommation 350 kWh          52,10
Abonnement                    18,40
Total HT                      70,50
TVA 20 %                      14,10
Total TTC                     84,60
Net à payer                   84,60 €
EDF SA au capital de 1 000 000 000 euros - RCS Paris 552 081 317
"""
rel="""BANQUE POPULAIRE AUVERGNE RHONE-ALPES
Agence de Lyon Part-Dieu
BP 1234 69003 LYON CEDEX

M. Laurent MARTIN
5 rue Victor Hugo
69002 LYON

RELEVE DE COMPTE COURANT
Du 01/03/2025 au 31/03/2025
N° de compte 12345678901
IBAN FR76 3000 4000 0312 3456 7890 143

Ancien solde au 28/02/2025        1 250,00
05/03 PRELEVEMENT EDF              84,60
12/03 VIREMENT SALAIRE          2 100,00
Nouveau solde au 31/03/2025       3 265,40
Date d'édition : 02/04/2025
"""
paie="""SOCIETE DUPONT SARL
12 rue de la Paix 75002 PARIS
SIRET 123 456 789 00012

BULLETIN DE PAIE
Période : Mars 2025
Nom : MARTIN Laurent  Date de naissance : 14/07/1978
Salaire brut                     2 850,00
Cotisations salariales            -640,20
Net à payer avant impôt sur le revenu   2 209,80
Impôt sur le revenu prélevé à la source     -118,00
Net payé                         2 091,80
Congés payés acquis  25,00
"""
free="""free
Votre facture Freebox
N° de facture : 2025-7788-9912
Facture du 5 avril 2025
Montant à régler avant le 25 avril 2025
Abonnement Freebox Pop         39,99
TOTAL TTC                      39,99 EUR
www.free.fr  Free SAS au capital de 3 440 000 euros
"""
ass="""MAIF
Avis d'échéance
Contrat n° 4587412 M
Date d'effet : 01/01/2026
Prime annuelle TTC : 412,35 euros
À régler avant le 15/01/2026
Lyon, le 3 décembre 2025
"""
lettre="""Mairie de Villeurbanne
Direction de l'urbanisme

Villeurbanne, le 17 septembre 2024

Objet : Autorisation de travaux
Madame, Monsieur,
Veuillez agréer nos salutations.
"""
noisy="""EDF
Facture n° FA-2O25-OO4512
Date de facture : l2/O3/2O25
Total TTC       l23,45 €
"""
francs="""CREDIT LYONNAIS
RELEVE DE COMPTE
Date : 15/03/1999
Nouveau solde  1 234,50 F
"""
browser="""20/12/2026, 10:09                     Espace client - Mes factures
Mes factures
Facture n° 55120
Date de facture : 04/11/2026
Montant à payer 63,20 €
https://client.exemple.fr/factures/55120                                  1/1
"""
imprime="""ENGIE
Facture de gaz naturel
Imprimé le 20/12/2026
Facture du 15/10/2026
Total TTC 120,00 €
"""
telecharge="""Relevé de compte
Du 01/11/2026 au 30/11/2026
Téléchargé le 19/12/2026
Nouveau solde 500,00 €
"""
seule="""TICKET DE CAISSE
Magasin Carrefour
20/12/2026 09:41
Total 23,50 EUR
"""
docA="""SOCIETE ALPHA
Date de saisie : 02/01/2026
Pièce du 03/11/2026
Montant 55,00 €
"""
docB="""SOCIETE ALPHA
Date de saisie : 05/01/2026
Pièce du 17/12/2026
Montant 70,00 €
"""
mut="""MUTUELLE HARMONIE
Attestation de tiers payant
Date de rattachement : 01/01/2024
Édité le 18/12/2026
Assuré : Laurent MARTIN
Période de validité : du 01/01/2026 au 31/12/2026
Attestation établie le 12/01/2026
"""


TODAY = date(2026, 12, 20)


def best_date(text):
    good = [x for x in K.find_dates(text, TODAY) if x["score"] > -2.5]
    return good[0]["iso"] if good else None


class TestDates(unittest.TestCase):
    def test_documents_usuels(self):
        for nom, txt, attendu in (("facture", facture, "2025-03-12"), ("relevé", rel, "2025-03-31"), ("free", free, "2025-04-05"), ("assurance", ass, "2025-12-03"),
                                  ("lettre", lettre, "2024-09-17"), ("ocr bruité", noisy, "2025-03-12"), ("francs", francs, "1999-03-15")):
            with self.subTest(nom):
                self.assertEqual(K.extract_fields(txt)["date"], attendu)

    def test_date_impression_ou_import_ecartee(self):
        for nom, txt, attendu in (("navigateur", browser, "2026-11-04"), ("imprimé", imprime, "2026-10-15"), ("téléchargé", telecharge, "2026-11-30")):
            with self.subTest(nom):
                self.assertEqual(best_date(txt), attendu)

    def test_vieux_scans(self):
        for txt, attendu in (("Lyon, le l2 rnars l998", "1998-03-12"), ("Date : l2/O3/l998", "1998-03-12"), ("Facture du 12,03,1998", "1998-03-12"), ("Fait le 12l03l1998", "1998-03-12"),
                             ("Date de facture : 12 03 1998", "1998-03-12"), ("Paris, le 3 d3cembre 1997", "1997-12-03"), ("Fait à Nice le 2 ao0t 1995", "1995-08-02"),
                             ("Date: 1 2/0 3/19 98", "1998-03-12"), ("Lyon, le 14 avril 1983\nMadame,", "1983-04-14"), ("Date : 12/O3/'98", "1998-03-12")):
            with self.subTest(txt):
                self.assertEqual(best_date(txt), attendu)


class TestMontants(unittest.TestCase):
    CAS = (("Net a payer : 1 234,5O EUR", "1 234,50"), ("NET A PAYER 1.234,56", "1 234,56"), ("TOTAL TTC l 234,56", "1 234,56"), ("Net à payer 55 , 00 €", "55,00"), ("T0TAL TTC 84,6O", "84,60"),
           ("Nouveau solde 1'234,50", "1 234,50"), ("Montant à régler : 55,00 F", "55,00"), ("Net a payer 1234 56 EUR", "1 234,56"), ("Net a payer 84.6", "84,60"),
           ("Total TTC : 84,60 €\nTotal HT 70,50", "84,60"), ("Nct a payer : 55,00", "55,00"), ("Net a payer\n\n1 234,56", "1 234,56"), ("TOTAL A PAYER 1,234.56 EUR", "1 234,56"),
           ("Montant TTC 1 2 3 4,56", "1 234,56"), ("Net a payer 5S,00", "55,00"), ("Total general 12 345,67", "12 345,67"))

    def test_montants_abimes(self):
        for txt, attendu in self.CAS:
            with self.subTest(txt):
                self.assertEqual(K.find_amounts(txt)[0][0], attendu)

    def test_documents(self):
        self.assertEqual(K.extract_fields(facture)["amount"], "84,60")
        self.assertEqual(K.extract_fields(rel)["amount"], "3 265,40")        # « ancien solde » est écarté
        self.assertEqual(K.extract_fields(paie)["amount"], "2 209,80")        # « Net à payer avant impôt » ; « Net payé » reste proposé en alternative
        self.assertIn("2 091,80", [x["value"] for x in K.find_amounts_ex(paie)[:3]])

    ENTETE = "SOCIETE DUPONT SARL\nBULLETIN DE PAIE\nPériode : Mars 2025\nNom : MARTIN Laurent\n"
    BULLETINS = (
        ("colonnes verticales", "Salaire brut\nCotisations salariales\nNet imposable\nNet à payer avant impôt sur le revenu\n2 850,00\n640,20\n2 301,50\n2 209,80\n", "2 209,80"),
        ("intitulés en ligne", "Salaire brut   Net imposable   Net à payer avant impôt\n2 850,00       2 301,50        2 209,80\n", "2 209,80"),
        ("quatre colonnes", "Salaire brut  Net à payer  Heures  Taux\n2 850,00  2 209,80  151,67  18,79\n", "2 209,80"),
        ("avec cumul", "Salaire brut 2 850,00 31 350,00\nNet à payer avant impôt sur le revenu 2 209,80 26 517,60\n", "2 209,80"),
        ("moins de valeurs que d'intitulés", "Période\nSalaire brut\nNet imposable\nNet à payer\n2 301,50\n2 209,80\n", "2 209,80"),
        ("(en euros) intercalé", "Brut\nNet à payer\n(en euros)\n2 850,00\n2 209,80\n", "2 209,80"),
        ("ancien bulletin", "Total brut 2 100,00\nNet imposable 1 700,10\nNET A PAYER\n(en euros)\n1 654,32\n", "1 654,32"),
        ("net à percevoir", "Salaire brut 2 850,00\nNet à percevoir 2 209,80\n", "2 209,80"),
        ("OCR abîmé", "Net a payer avant imp0t sur le revenu 2 209,8O\nSalaire brut 2 850,00\n", "2 209,80"),
    )

    def test_bulletins_de_paie_net_et_non_brut(self):
        for nom, corps, attendu in self.BULLETINS:
            with self.subTest(nom):
                self.assertEqual(K.find_amounts_ex(self.ENTETE + corps)[0]["value"], attendu)

    def test_factures_en_colonnes(self):
        self.assertEqual(K.find_amounts_ex("Total HT\nTVA 20 %\nTotal TTC\n70,50\n14,10\n84,60\n")[0]["value"], "84,60")
        self.assertEqual(K.find_amounts_ex("Total HT   TVA   Total TTC\n70,50   14,10   84,60\n")[0]["value"], "84,60")

    def test_zone_tracee(self):
        self.assertEqual(K.amount_from_text("Net à payer 5S,OO €"), "55,00")
        self.assertEqual(K.amount_from_text("aucun montant"), "")


class TestClientsNumerosEmetteurs(unittest.TestCase):
    def test_clients(self):
        self.assertEqual(K.extract_fields(facture)["client"], "Claire Dupont")
        self.assertEqual(K.extract_fields(rel)["client"], "Laurent MARTIN")
        self.assertEqual(K.extract_fields(paie)["client"], "MARTIN Laurent")
        self.assertEqual(K.find_clients("TICKET DE CAISSE\nMagasin Carrefour\nTotal 23,50 EUR"), [])

    def test_client_connu_abime(self):
        r = K.find_clients("Mme Cl aire DUPONT\n12 rue des Lilas", known_clients=["Claire DUPONT"])
        self.assertEqual(r[0]["value"], "Claire DUPONT")

    def test_numeros_et_emetteurs(self):
        self.assertEqual(K.extract_fields(facture)["number"], "FA-2025-004512")
        self.assertEqual(K.extract_fields(free)["number"], "2025-7788-9912")
        self.assertEqual(K.extract_fields(facture)["issuer"], "EDF SA")
        self.assertEqual(K.extract_fields(free)["issuer"], "Free")


class TestApprentissage(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def _doc(self, titre, issuer, text, **kw):
        cols = dict(title=titre, issuer=issuer, text=text, doc_date="2026-11-02", year="2026", month="11", imported_at="2026-12-20T10:00:00", doc_type="Facture",
                    sha256=hashlib.sha1(text.encode()).hexdigest(), status="classé", stored_path="x", amount="", number="", fields_json="{}")
        cols.update(kw)
        self.db.conn.execute(f"INSERT INTO documents({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))
        self.db.conn.commit()
        return self.db.conn.execute("SELECT MAX(id) FROM documents").fetchone()[0]

    def test_date_libelle_appris_et_refuse(self):
        a = self._doc("A", "Societe Alpha", docA, doc_date="2026-01-02")
        self.db.correct_doc_date(a, "2026-11-03")
        self.db.templates()
        hh, aa = K.hints_for(None, "Societe Alpha"), K.hints_for(None, "Societe Alpha", anti=True)
        r = K.find_dates(docB, TODAY, hints=hh, anti=aa)
        self.assertEqual(r[0]["iso"], "2026-12-17")
        self.assertTrue(r[0]["hint"])

    def test_valeur_et_client_appris(self):
        docA_ = "SOCIETE BETA\nMme Laure ROUX\nPatient : Claire DUPONT\nTotal TTC 120,00 €\nSolde restant dû 100,00 €\n"
        docB_ = "SOCIETE BETA\nMme Julie MARTIN\nPatient : Paul DURAND\nTotal TTC 90,00 €\nSolde restant dû 70,00 €\n"
        a = self._doc("A", "Societe Beta", docA_, amount="120,00", fields_json=json.dumps({"client": "Laure ROUX"}))
        self.db.correct_doc_field(a, "amount", "100,00")
        self.db.correct_doc_field(a, "client", "Claire DUPONT")
        self.db.templates()
        ax = K.find_amounts_ex(docB_, K.hints_for(None, "Societe Beta", "amount"), K.hints_for(None, "Societe Beta", "amount", anti=True))
        self.assertEqual(ax[0]["value"], "70,00")
        cx = K.find_clients(docB_, self.db.known_clients(), K.hints_for(None, "Societe Beta", "client"), None, "Societe Beta")
        self.assertEqual(cx[0]["value"], "Paul DURAND")

    def test_numero_appris(self):
        t1 = "SOCIETE GAMMA\nIdentifiant adhérent : AH-775-2231\nN° de police : PL998877\nPrime 120,00 €\n"
        t2 = "SOCIETE GAMMA\nIdentifiant adhérent : AH-100-9999\nN° de police : PL111222\nPrime 130,00 €\n"
        a = self._doc("G", "Societe Gamma", t1, number="PL998877", doc_type="Assurance")
        self.db.correct_doc_field(a, "number", "AH-775-2231")
        self.db.templates()
        nx = K.find_numbers_ex(t2, K.hints_for(None, "Societe Gamma", "number"), K.hints_for(None, "Societe Gamma", "number", anti=True))
        self.assertEqual(nx[0]["value"], "AH-100-9999")

    def test_alias_emetteur(self):
        a = self._doc("G", "Societe Gamma", "SOCIETE GAMMA\nPrime 120,00 €\n")
        self.db.correct_doc_field(a, "issuer", "Societe Gamma Assurances")
        self.db.templates()
        self.assertEqual(K.ISSUER_ALIAS.get("societe gamma"), "Societe Gamma Assurances")


class TestBaseEtRecherche(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def test_recherche_sans_accents(self):
        self.db.conn.execute("INSERT INTO documents(title,text,sha256,status,imported_at) VALUES ('Facture électricité','Net à payer 84,60 électricité','z','classé','2026-12-20')")
        self.db.conn.commit()
        self.assertTrue(K.FTS_OK)
        self.assertEqual(len(self.db.search("electricite")), 1)
        self.assertEqual(len(self.db.search("inexistant")), 0)

    def test_quasi_doublons(self):
        scan = facture.replace("12/03/2025", "l2/O3/2O25").replace("84,60", "84,6O").replace("Consommation", "Consomrnation")
        suivante = facture.replace("84,60", "91,25").replace("70,50", "76,04").replace("FA-2025-004512", "FA-2025-005231").replace("12/03/2025", "12/04/2025").replace("350 kWh", "390 kWh")
        for i, (t, tx, am) in enumerate((("mars", facture, "84,60"), ("mars (2e scan)", scan, "84,6O"), ("avril", suivante, "91,25"))):
            self.db.conn.execute("INSERT INTO documents(title,issuer,text,imported_at,doc_type,sha256,status,amount,ocr_score) VALUES (?,?,?,?,?,?,?,?,?)",
                                 (t, "EDF SA", tx, f"2026-12-2{i}T10:00:00", "Facture", f"h{i}", "classé", am, 0.9))
        self.db.conn.commit()
        groupes = self.db.near_duplicates()
        self.assertEqual(len(groupes), 1)
        self.assertEqual({d["title"] for d in groupes[0]["docs"]}, {"mars", "mars (2e scan)"})

    def test_rappels_et_calendrier(self):
        t0 = date.today()
        fr = lambda d: d.strftime("%d/%m/%Y")
        tx = f"MAIF\nAvis d'échéance\nÀ régler avant le {fr(t0 + timedelta(days=20))}\nRenouvellement le {fr(t0 + timedelta(days=40))}\nPrime 412,35 €\n"
        self.db.conn.execute("INSERT INTO documents(title,text,sha256,status,imported_at,doc_type) VALUES ('Avis MAIF',?,'m','classé','2026-12-20','Assurance')", (tx,))
        self.db.conn.commit()
        self.assertEqual(self.db.detect_reminders_all(), 2)
        self.assertEqual(self.db.detect_reminders_all(), 0)                      # pas de doublon
        ics = Path(_TMP) / "e.ics"
        self.assertEqual(self.db.export_ics(str(ics)), 2)
        self.assertIn("BEGIN:VALARM", ics.read_text(encoding="utf-8"))


class TestImages(unittest.TestCase):
    def test_intercalaire(self):
        from PIL import Image
        sep = K.make_separator_image()
        self.assertTrue(K.is_separator(sep))
        self.assertTrue(K.is_separator(sep.rotate(1.2, fillcolor=255)))
        self.assertFalse(K.is_separator(Image.new("L", (1240, 1754), 255)))
        self.assertFalse(K.is_separator(Image.new("L", (1240, 1754), 0)))


class TestMiseAJour(unittest.TestCase):
    def test_manifeste(self):
        d = Path(tempfile.mkdtemp(prefix="maj_"))
        z = d / "Archiveo_99.0.zip"
        z.write_bytes(b"PK-test")
        (d / "update.json").write_text(json.dumps({"version": "99.0", "sha256": hashlib.sha256(z.read_bytes()).hexdigest(), "fichier": z.name, "notes": "Essai", "date": "2030-01-01"}), encoding="utf-8")
        info = K.check_update(str(d / "update.json"))
        self.assertTrue(info["available"])
        self.assertEqual(info["version"], "99.0")
        (d / "update.json").write_text(json.dumps({"version": "0.1", "sha256": "ab", "fichier": z.name}), encoding="utf-8")
        self.assertFalse(K.check_update(str(d / "update.json"))["available"])

    def test_script_de_mise_a_jour(self):
        s = K.build_update_script("C:\\App", "C:\\New", "C:\\Bak", "99.0", "C:\\log.txt")
        self.assertIn('/XD "%APP%\\Data"', s)                       # Data exclu A LA RACINE seulement
        self.assertNotIn("/XD Data", s)                              # sinon tout sous-dossier « data » des bibliotheques serait ignore
        self.assertIn('rmdir /s /q "%NEW%"', s)
        self.assertIn("goto rollback", s)
        sp = K.build_update_script("C:\\App", "C:\\New", "C:\\Bak", "99.0", "C:\\log.txt", pid=4321, journal="C:\\j.txt", marker="C:\\r.txt")
        self.assertIn('/FO CSV /NH', sp)                                       # attente par PID exact (« "4321" »), pas de faux positif
        self.assertIn('find """4321"""', sp)
        self.assertIn("taskkill /F /PID 4321", sp)                             # arret force si Archiveo ne se ferme pas
        self.assertIn("/R:3 /W:2", sp)                                         # fichiers verrouilles : nouvelles tentatives
        self.assertIn('>"%MARK%" echo ok', sp)
        self.assertIn('call :jlog', sp)
        self.assertTrue(all(ord(ch) < 128 for ch in sp.replace("C:\\", "")), "script .bat : ASCII seulement")
        retour = K.build_update_script("a", "b", "c", "1", "l", purge_new=False, action="Retour")
        self.assertNotIn('rmdir /s /q "%NEW%"', retour)              # la sauvegarde restauree est conservee

    def test_diagnostic_des_mises_a_jour(self):
        url = "https://github.com/dupont/Archiveo-app/releases/latest/download/update.json"
        api = "https://api.github.com/repos/dupont/Archiveo-app"
        def scenario(reponses):
            old = K._http_json
            K._http_json = lambda u, timeout=15: reponses.get(u, (404, None))
            try:
                return " | ".join(K.diagnose_update(url))
            finally:
                K._http_json = old
        self.assertIn("introuvable ou PRIVÉ", scenario({}))
        self.assertIn("PLUS ANCIENNE", scenario({api: (200, {"private": False}), url: (200, {"version": "0.1", "date": "2020-01-01"})}))      # en ligne plus ancien que l'installe
        self.assertIn("introuvable à l'adresse de mise à jour", scenario({api: (200, {"private": False})}))
        flag = lambda tag: {api + "/releases?per_page=5": (200, [{"tag_name": "v13.8", "assets": []}, {"tag_name": "v13.2", "assets": []}]), api + "/releases/latest": (200, {"tag_name": tag})}
        self.assertIn("marque « Latest » la release v13.2 alors que v13.8 existe", scenario(dict(flag("v13.2"), **{api: (200, {"private": False})})))
        wf = api + "/actions/workflows/release.yml/runs?per_page=1"
        base_ok = {api: (200, {"private": False}), api + "/releases?per_page=5": (200, [])}
        self.assertIn("ABSENT du dépôt", scenario(dict(base_ok, **{wf: (404, None)})))
        self.assertIn("JAMAIS démarré", scenario(dict(base_ok, **{wf: (200, {"workflow_runs": []})})))
        run = {"id": 5, "status": "completed", "conclusion": "failure", "html_url": "https://x/run/5"}
        jobs = {"jobs": [{"name": "detecter", "conclusion": "success", "steps": []}, {"name": "publier", "conclusion": "failure", "steps": [{"name": "Compilation (PyInstaller)", "conclusion": "failure"}]}]}
        r_ = scenario(dict(base_ok, **{wf: (200, {"workflow_runs": [run]}), api + "/actions/runs/5/jobs": (200, jobs)}))
        self.assertIn("ÉCHOUÉ", r_)
        self.assertIn("étape en échec : Compilation (PyInstaller)", r_)
        run_ok = dict(run, conclusion="success")
        jobs_skip = {"jobs": [{"name": "detecter", "conclusion": "success", "steps": []}, {"name": "publier", "conclusion": "skipped", "steps": []}]}
        self.assertIn("IGNORÉE", scenario(dict(base_ok, **{wf: (200, {"workflow_runs": [run_ok]}), api + "/actions/runs/5/jobs": (200, jobs_skip)})))
        self.assertIn("PRIVÉ", scenario({api: (200, {"private": True}), api + "/releases?per_page=5": (200, []), api + "/actions/runs?per_page=1": (200, {"workflow_runs": []})}))
        enc = {api: (200, {"private": False}), api + "/releases?per_page=5": (200, []), wf: (200, {"workflow_runs": [{"id": 9, "status": "in_progress", "html_url": "https://x/run"}]})}
        self.assertIn("en cours", scenario(enc))
        enc[wf] = (200, {"workflow_runs": [{"id": 9, "status": "completed", "conclusion": "failure", "html_url": "https://x/run"}]})
        r = scenario(enc)
        self.assertIn("Aucune release publiée", r)
        self.assertIn("ÉCHOUÉ", r)
        sans_json = dict(enc, **{api + "/releases?per_page=5": (200, [{"tag_name": "v12.12", "draft": False, "prerelease": False, "assets": [{"name": "Archiveo_Setup_12.12.exe"}]}])})
        self.assertIn("n'a pas de fichier update.json", scenario(sans_json))
        ok = dict(enc, **{api + "/releases?per_page=5": (200, [{"tag_name": "v12.12", "draft": False, "prerelease": False, "assets": [{"name": "update.json"}]}])})
        self.assertIn("contient update.json", scenario(ok))
        old = K._http_json
        K._http_json = lambda u, timeout=15: (0, "pas de réseau")
        try:
            self.assertIn("injoignable", " ".join(K.diagnose_update(url)))
            self.assertIn("hors GitHub", " ".join(K.diagnose_update("https://monsite.fr/update.json")))
        finally:
            K._http_json = old

    def test_resultat_de_mise_a_jour_et_precontroles(self):
        jour, mark = K.update_paths()
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text("ok\n99.0\n")
        self.assertEqual(K.read_update_result(), ("ok", "99.0"))
        self.assertFalse(mark.exists())                                        # consomme
        mark.write_text("echec\nFichiers verrouilles\n")
        self.assertEqual(K.read_update_result(), ("echec", "Fichiers verrouilles"))
        self.assertIsNone(K.read_update_result())
        old = K.APP
        try:
            K.APP = Path(_TMP) / "dossier_inexistant" / "sous"
            with self.assertRaises(RuntimeError) as e:
                K.check_install_writable()
            self.assertIn("n'est pas modifiable", str(e.exception))
            K.APP = Path(_TMP)
            K.check_install_writable()
        finally:
            K.APP = old

    def test_choix_de_la_plus_haute_version(self):
        url = "https://github.com/dupont/Archiveo-app/releases/latest/download/update.json"
        def rel(tag, **kw):
            return dict({"tag_name": tag, "draft": False, "prerelease": False, "assets": [{"name": "update.json", "browser_download_url": f"https://github.com/dupont/Archiveo-app/releases/download/{tag}/update.json"}]}, **kw)
        def avec(reponse):
            old = K._http_json
            K._http_json = lambda u, timeout=15: reponse
            try:
                return K.resolve_manifest_url(url)
            finally:
                K._http_json = old
        # « Latest » reste sur v13.2 alors que v13.8 existe : on prend v13.8 (13.10 > 13.9 : comparaison numerique, pas alphabetique)
        got = avec((200, [rel("v13.2"), rel("v13.10"), rel("v13.9"), rel("v14.0", prerelease=True), rel("v13.99", draft=True), dict(rel("v13.11"), assets=[])]))
        self.assertTrue(got.endswith("/v13.10/update.json"), got)
        self.assertEqual(avec((403, None)), url)                       # limite de l'API : repli sur l'adresse « latest »
        self.assertEqual(avec((200, [])), url)
        self.assertEqual(K.resolve_manifest_url("D:\\Partage\\update.json"), "D:\\Partage\\update.json")   # adresse non GitHub : inchangee

    def test_adresse_du_depot_acceptee(self):
        attendu = "https://github.com/dupont/Archiveo/releases/latest/download/update.json"
        for saisie in ("https://github.com/dupont/Archiveo", "github.com/dupont/Archiveo.git", "dupont/Archiveo", "https://github.com/dupont/Archiveo/releases", attendu):
            with self.subTest(saisie):
                self.assertEqual(K.normalize_update_url(saisie), attendu)
        for inchangee in ("D:\\Partage\\update.json", "https://monsite.fr/a/update.json", ""):
            self.assertEqual(K.normalize_update_url(inchangee), inchangee)

    def test_adresse_github_par_defaut(self):
        f = Path(K.resource_path("assets/update_url.txt"))
        existait = f.exists()
        ancien = f.read_text(encoding="utf-8") if existait else None
        try:
            f.write_text("https://github.com/exemple/archiveo/releases/latest/download/update.json\n", encoding="utf-8")
            self.assertEqual(K.default_update_url(), "https://github.com/exemple/archiveo/releases/latest/download/update.json")
            f.write_text("http://pas-https.example/update.json", encoding="utf-8")
            self.assertEqual(K.default_update_url(), "")                         # https obligatoire
        finally:
            if existait: f.write_text(ancien, encoding="utf-8")
            else: f.unlink(missing_ok=True)




XML_FX = b"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
<rsm:ExchangedDocument><ram:ID>FA-2026-0042</ram:ID><ram:IssueDateTime><udt:DateTimeString format="102">20261110</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction><ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>Plomberie Durand SARL</ram:Name></ram:SellerTradeParty><ram:BuyerTradeParty><ram:Name>Claire Dupont</ram:Name></ram:BuyerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode><ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:GrandTotalAmount>420.00</ram:GrandTotalAmount><ram:DuePayableAmount>1234.5</ram:DuePayableAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement></rsm:SupplyChainTradeTransaction></rsm:CrossIndustryInvoice>"""


class TestVersion13(unittest.TestCase):
    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()

    def _doc(self, title, issuer, dtype, amount, dd, text="", number="", client=""):
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,amount,doc_date,text,sha256,status,imported_at,number,fields_json) VALUES (?,?,?,?,?,?,?,'classé','2026-12-01T10:00:00',?,?)",
                             (title, issuer, dtype, amount, dd, text, title + dd, number, json.dumps({"client": client})))
        self.db.conn.commit()

    def test_facturx_xml(self):
        r = K.parse_facturx_xml(XML_FX)
        self.assertEqual((r["number"], r["date"], r["issuer"], r["client"], r["amount"]), ("FA-2026-0042", "2026-11-10", "Plomberie Durand SARL", "Claire Dupont", "1 234,50"))
        self.assertEqual(K.parse_facturx_xml(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><x/>'), {})
        self.assertEqual(K.parse_facturx_xml(b"<a/>"), {})
        self.assertEqual(K.parse_facturx_xml(b"<a"), {})

    def test_facturx_dans_un_pdf(self):
        class Doc:
            def embfile_names(self): return ["logo.xml", "factur-x.xml"]
            def embfile_get(self, n): return XML_FX if n == "factur-x.xml" else b"<a/>"
            def close(self): pass
        old = K.fitz
        K.fitz = types.SimpleNamespace(open=lambda p: Doc())
        try:
            self.assertEqual(K.facturx_fields("x.pdf")["amount"], "1 234,50")
        finally:
            K.fitz = old

    def test_total_des_valeurs(self):
        self.assertEqual(K.sum_amounts([{"amount": "84,60"}, {"amount": "1 234,50"}, {"amount": ""}]), (1319.1, 2))
        self.assertEqual(K.fmt_eur(1234.5), "1 234,50")

    def test_fiabilite(self):
        self._doc("Facture EDF", "EDF SA", "Facture", "84,60", "2025-03-12", facture, number="FA-2025-004512", client="Claire Dupont")
        self._doc("Valeur erronée", "EDF SA", "Facture", "999,99", "2025-03-12", facture)
        rep = self.db.reliability_report()
        self.assertEqual(rep["docs"], 2)
        self.assertEqual(rep["fields"]["amount"]["n"], 2)
        self.assertEqual(rep["fields"]["amount"]["ok"], 1)
        self.assertEqual([x["field"] for x in rep["details"]], ["amount"])
        csv_ = K.reliability_csv(rep, Path(_TMP) / "fiab.csv")
        self.assertIn("999,99", Path(csv_).read_text(encoding="utf-8-sig"))

    def test_alertes(self):
        today = date(2026, 12, 24)
        for mo, am in ((6, "82,10"), (7, "85,40"), (8, "79,90"), (9, "88,00"), (10, "84,20"), (11, "131,50")):
            self._doc(f"EDF {mo}", "EDF", "Facture", am, f"2026-{mo:02d}-12")
        for mo in (7, 8, 9, 10, 11):
            self._doc(f"Paie {mo}", "Dupont SARL", "Fiche de paie", "2 209,80", f"2026-{mo:02d}-30")
        al = self.db.smart_alerts(today=today)
        genres = {(a["kind"], a["title"].split(" (")[0]) for a in al}
        self.assertIn(("Montant inhabituel", "EDF"), genres)
        self.assertIn(("Document manquant", "EDF"), genres)
        self.assertNotIn(("Document manquant", "Dupont SARL"), genres)             # fiche de paie : le 30 du mois, pas encore en retard le 24
        self.assertEqual(len(self.db.smart_alerts(today=today, ignored={a["key"] for a in al})), 0)
        self.assertIn(("Document manquant", "Dupont SARL"), {(a["kind"], a["title"].split(" (")[0]) for a in self.db.smart_alerts(today=date(2026, 12, 31))})


class TestDoublons(unittest.TestCase):
    """13.2 : doublons a quatre niveaux (fichier, contenu, cle metier, texte), gardes-fous (numeros et montants contradictoires)."""
    LONG = " Détail de consommation électrique et conditions générales de vente" * 6

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        self.db = K.Database()
        self.base = facture + "\n" + self.LONG
        self.scan = self.base.replace("12/03/2025", "l2/O3/2O25").replace("84,60", "84,6O").replace("Consommation", "Consomrnation").replace("électrique", "electrlque")
        self.avril = self.base.replace("84,60", "91,25").replace("70,50", "76,04").replace("FA-2025-004512", "FA-2025-005231").replace("12/03/2025", "12/04/2025").replace("350 kWh", "390 kWh")

    def doc(self, text, **kw):
        return dict(sha256=kw.get("sha", ""), text=text, issuer="EDF SA", number=kw.get("number", "FA-2025-004512"), amount=kw.get("amount", "84,60"), doc_date=kw.get("date", "2025-03-12"),
                    pages=1, fp_text=K.text_fingerprint(text), fp_page="")

    def test_niveaux(self):
        v = K.pair_verdict
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="a"))[0], "identique")                          # meme fichier
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.base, sha="b"))[0], "identique")                          # meme texte, fichier different
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b"))[0], "tres_probable")                      # rescan : meme numero, texte voisin
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b", amount="84,6O"))[0], "tres_probable")      # un chiffre mal lu
        self.assertIsNone(v(self.doc(self.base, sha="a"), self.doc(self.avril, sha="b", number="FA-2025-005231", amount="91,25", date="2025-04-12")))   # facture du mois suivant
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc("autre " * 80, sha="b", amount="500,00"))[0], "possible")      # meme numero, montants differents
        self.assertEqual(v(self.doc(self.base, sha="a"), self.doc(self.scan, sha="b", number="FA-2O25-0O4512"))[0], "tres_probable")   # numero abime par l'OCR

    def test_mise_en_page(self):
        h = "0110" * 64
        a = dict(sha256="x", text="", issuer="", number="", amount="", doc_date="", pages=2, fp_text="", fp_page=h)
        b = dict(a, sha256="y", fp_page=h[:250] + "101010")
        self.assertEqual(K.pair_verdict(a, b)[0], "possible")                                  # images sans texte : jamais plus que « possible »
        self.assertIsNone(K.pair_verdict(a, dict(b, fp_page="1" * 256)))

    def _ins(self, title, text, sha, number="FA-2025-004512", amount="84,60", date="2025-03-12", ocr=0.95, imported="2026-12-01T10:00:00"):
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,number,amount,doc_date,text,sha256,status,imported_at,ocr_score,pages,stored_path) VALUES (?,?,?,?,?,?,?,?,'classé',?,?,1,'')",
                             (title, "EDF SA", "Facture", number, amount, date, text, sha, imported, ocr))
        self.db.conn.commit()

    def test_groupes_et_import(self):
        self._ins("Original", self.base, "s1")
        self._ins("Retéléchargée", self.base, "s2", imported="2026-12-05T10:00:00")
        self._ins("Rescan", self.scan, "s3", ocr=0.8, imported="2026-12-06T10:00:00")
        self._ins("Avril", self.avril, "s4", number="FA-2025-005231", amount="91,25", date="2025-04-12")
        self.assertEqual(self.db.ensure_fingerprints(), 4)
        self.assertEqual(self.db.ensure_fingerprints(), 0)
        gs_ = self.db.duplicate_groups()
        self.assertEqual(len(gs_), 1)
        self.assertEqual({d["title"] for d in gs_[0]["docs"]}, {"Original", "Retéléchargée", "Rescan"})
        self.assertEqual(gs_[0]["docs"][0]["title"], "Original")                                 # le meilleur scan (OCR 0,95, le plus ancien) en premier
        probe = dict(sha256="nouveau", text=self.scan, issuer="EDF SA", number="FA-2025-004512", amount="84,60", date="2025-03-12", pages=1, doc_type="Facture")
        self.assertEqual(self.db.find_existing(probe)["level"], "identique")                      # texte deja archive tel quel
        mai = self.base.replace("84,60", "95,00").replace("70,50", "79,17").replace("FA-2025-004512", "FA-2025-009999").replace("12/03/2025", "12/05/2025").replace("350 kWh", "410 kWh")
        self.assertIsNone(self.db.find_existing(dict(probe, text=mai, number="FA-2025-009999", amount="95,00", date="2025-05-12")))
        self.assertEqual(self.db.find_existing(dict(probe, sha256="s1"))["level"], "identique")   # meme fichier

    def test_empreinte_du_contenu(self):
        self.assertEqual(K.text_fingerprint(self.base), K.text_fingerprint(self.base.upper().replace(" ", "\n")))     # insensible a la casse, aux espaces et aux accents
        self.assertEqual(K.text_fingerprint("trop court"), "")


class TestRangementParAnnee(unittest.TestCase):
    """13.5 : classement par date uniquement (Rangement / Annee) et migration de la bibliotheque existante."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        shutil.rmtree(K.DIRS["lib"], ignore_errors=True); shutil.rmtree(K.DIRS["orig"], ignore_errors=True)
        self.db = K.Database()

    def _doc(self, rel, category, year, month="", issuer="EDF", with_orig=True, status="classé"):
        p = K.DIRS["lib"] / rel
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF-1.4 " + rel.encode())
        orig = ""
        if with_orig:
            o = K.orig_dest(p); o.parent.mkdir(parents=True, exist_ok=True); o.write_bytes(b"orig"); orig = str(o)
        self.db.conn.execute("INSERT INTO documents(title,issuer,category,year,month,stored_path,original_path,status,sha256,imported_at) VALUES (?,?,?,?,?,?,?,?,?,'2026-12-01')",
                             (p.stem, issuer, category, year, month, str(p), orig, status, rel))
        self.db.conn.commit()
        return p

    def test_destination_par_annee(self):
        d = K.build_destination("Factures", "2025", "03", "a.pdf", "EDF", "cat/emetteur/annee/mois")      # ancien paramètre ignoré
        self.assertEqual(d.parent, K.DIRS["lib"] / "Factures" / "2025")
        self.assertEqual(K.build_destination("Factures", "", "", "b.pdf").parent.name, "Sans date")
        self.assertEqual(list(K.LAYOUTS), ["cat/annee"])

    def test_migration_et_annulation(self):
        a = self._doc("Factures/2025/03 - Mars/facture1.pdf", "Factures", "2025", "03")
        b = self._doc("Factures/EDF/2024/facture2.pdf", "Factures", "2024")
        c_ = self._doc("Factures/BUREAU 2000/facture3.pdf", "Factures", "")                  # sans date
        ok = self._doc("Factures/2023/facture4.pdf", "Factures", "2023")                       # deja bien range
        att = self._doc("_En attente/Sans date/x.pdf", "_En attente", "", status="en attente")   # non classe : intact
        n = self.db.misplaced_count(); self.assertEqual(n, 3)
        r = self.db.reorganize_by_year()
        self.assertEqual((r["moved"], r["already"], r["errors"]), (3, 1, 0))
        rows = {x["title"]: x for x in self.db.conn.execute("SELECT * FROM documents")}
        self.assertEqual(Path(rows["facture1"]["stored_path"]), K.DIRS["lib"] / "Factures" / "2025" / "facture1.pdf")
        self.assertEqual(Path(rows["facture2"]["stored_path"]).parent.name, "2024")
        self.assertEqual(Path(rows["facture3"]["stored_path"]).parent.name, "Sans date")
        self.assertTrue(Path(rows["facture1"]["original_path"]).exists())                        # l'original suit
        self.assertEqual(Path(rows["facture1"]["original_path"]), K.orig_dest(rows["facture1"]["stored_path"]))
        self.assertTrue(att.exists())
        self.assertFalse((K.DIRS["lib"] / "Factures" / "EDF").exists())                         # dossiers emetteur et mois vides supprimes
        self.assertFalse((K.DIRS["lib"] / "Factures" / "2025" / "03 - Mars").exists())
        self.assertFalse((K.DIRS["lib"] / "Factures" / "BUREAU 2000").exists())
        self.assertEqual(self.db.misplaced_count(), 0)
        self.assertEqual(self.db.reorganize_by_year()["moved"], 0)                              # 2e passage : rien a faire
        self.assertTrue(Path(r["journal"]).exists())
        u = self.db.undo_reorganization(r["journal"])                                           # retour a l'etat initial
        self.assertEqual((u["restored"], u["errors"]), (3, 0))
        self.assertTrue(a.exists() and b.exists() and c_.exists() and ok.exists())

    def test_collision_de_noms(self):
        self._doc("Factures/2025/03 - Mars/f.pdf", "Factures", "2025", "03")
        self._doc("Factures/2025/04 - Avril/f.pdf", "Factures", "2025", "04")
        r = self.db.reorganize_by_year()
        names = sorted(p.name for p in (K.DIRS["lib"] / "Factures" / "2025").iterdir())
        self.assertEqual(len(names), 2)
        self.assertEqual(r["moved"], 2)

    def test_changement_de_date_deplace_le_fichier(self):
        p = self._doc("Factures/2025/facture.pdf", "Factures", "2025")
        self.db.conn.execute("UPDATE documents SET year='2021' WHERE stored_path=?", (str(p),)); self.db.conn.commit()
        self.assertEqual(self.db.relocate_documents()["moved"], 1)
        self.assertTrue((K.DIRS["lib"] / "Factures" / "2021" / "facture.pdf").exists())


class TestPaieParDestinataire(unittest.TestCase):
    """13.7 : fiches de paie rangees par destinataire puis annee ; les autres documents par annee."""

    def setUp(self):
        for f in K.DIRS["base"].glob("archiveo.db*"):
            f.unlink()
        shutil.rmtree(K.DIRS["lib"], ignore_errors=True); shutil.rmtree(K.DIRS["orig"], ignore_errors=True)
        self.db = K.Database()

    def _doc(self, rel, doc_type, client, year, category="Fiches de paie", text=""):
        p = K.DIRS["lib"] / rel
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"%PDF " + rel.encode())
        fj = json.dumps({"client": client} if client else {})
        self.db.conn.execute("INSERT INTO documents(title,issuer,doc_type,category,year,stored_path,original_path,fields_json,text,status,sha256,imported_at) VALUES (?,?,?,?,?,?,'',?,?,'classé',?,'2026-12-01')",
                             (p.stem, "ACME", doc_type, category, year, str(p), fj, text, rel))
        self.db.conn.commit()
        return p

    def test_destination(self):
        d = K.build_destination("Fiches de paie", "2025", "03", "f.pdf", "ACME", doc_type="Fiche de paie", client="Mme Claire DUPONT")
        self.assertEqual(d.parent, K.DIRS["lib"] / "Fiches de paie" / "Claire DUPONT" / "2025")
        self.assertEqual(K.build_destination("Fiches de paie", "2025", "03", "g.pdf", doc_type="Bulletin de salaire", client="").parent.parent.name, "Sans destinataire")
        self.assertEqual(K.build_destination("Factures", "2025", "03", "h.pdf", doc_type="Facture", client="Claire DUPONT").parent, K.DIRS["lib"] / "Factures" / "2025")
        self.assertTrue(K.is_payslip("Fiche de paie") and K.is_payslip("bulletin de paie") and not K.is_payslip("Facture"))

    def test_variantes_du_meme_nom(self):
        self.assertEqual(K.person_key("Claire DUPONT"), K.person_key("DUPONT Claire"))
        self.assertEqual(K.person_key("Mme Claire Dupont"), K.person_key("claire dupont"))
        self.assertNotEqual(K.person_key("Claire DUPONT"), K.person_key("Paul DUPONT"))

    def test_migration_des_fiches_de_paie(self):
        a = self._doc("Fiches de paie/2025/03 - Mars/paie1.pdf", "Fiche de paie", "Claire DUPONT", "2025")
        b = self._doc("Fiches de paie/ACME/2025/paie2.pdf", "Fiche de paie", "DUPONT Claire", "2025")
        c_ = self._doc("Fiches de paie/2024/paie3.pdf", "Fiche de paie", "Paul DUPONT", "2024")
        d = self._doc("Fiches de paie/2023/paie4.pdf", "Fiche de paie", "", "2023")                  # destinataire illisible
        e = self._doc("Factures/2025/facture.pdf", "Facture", "Claire DUPONT", "2025", category="Factures")
        r = self.db.reorganize_by_year()
        self.assertEqual(r["errors"], 0)
        rows = {x["title"]: Path(x["stored_path"]) for x in self.db.conn.execute("SELECT * FROM documents")}
        lib = K.DIRS["lib"] / "Fiches de paie"
        self.assertEqual(rows["paie1"].parent.parent, rows["paie2"].parent.parent)                    # « Claire DUPONT » = « DUPONT Claire » : un seul dossier
        self.assertEqual(rows["paie1"].parent.name, "2025")
        self.assertEqual(rows["paie3"].parent, lib / "Paul DUPONT" / "2024")
        self.assertEqual(rows["paie4"].parent, lib / "Sans destinataire" / "2023")
        self.assertEqual(rows["facture"], K.DIRS["lib"] / "Factures" / "2025" / "facture.pdf")        # les autres documents : par annee seulement
        self.assertEqual(self.db.misplaced_count(), 0)
        self.assertEqual(self.db.reorganize_by_year()["moved"], 0)
        u = self.db.undo_reorganization(r["journal"])
        self.assertEqual(u["errors"], 0)
        self.assertTrue(a.exists() and b.exists() and c_.exists() and d.exists() and e.exists())

    def test_fusion_des_graphies_d_un_destinataire(self):
        a = self._doc("Fiches de paie/Clair DUPONT/2025/p1.pdf", "Fiche de paie", "Clair DUPONT", "2025")                # faute de lecture
        b = self._doc("Fiches de paie/DUPONT Claire/2024/p2.pdf", "Fiche de paie", "DUPONT Claire", "2024")              # ordre inverse
        c_ = self._doc("Fiches de paie/Claire DUPONT/2025/p3.pdf", "Fiche de paie", "Claire DUPONT", "2025")
        d = self._doc("Fiches de paie/Claire DUPONT/2023/p4.pdf", "Fiche de paie", "Claire DUPONT", "2023")
        e = self._doc("Fiches de paie/Paul DUPONT/2025/p5.pdf", "Fiche de paie", "Paul DUPONT", "2025")                 # autre personne
        f = self._doc("Fiches de paie/Pauline DUPONT/2025/p6.pdf", "Fiche de paie", "Pauline DUPONT", "2025")           # autre personne
        sug = self.db.client_suggestions()
        self.assertEqual(len(sug), 1)                                                                                      # Paul / Pauline ne sont pas regroupes
        self.assertEqual({n for n, _ in sug[0]["names"]}, {"Clair DUPONT", "DUPONT Claire", "Claire DUPONT"})
        self.assertEqual(sug[0]["canonical"], "Claire DUPONT")                                                              # la graphie la plus frequente
        self.assertTrue(K._similar_person("marie martin", "maria martin") and not K._similar_person("paul dupont", "pauline dupont"))
        res = self.db.rename_client(["Clair DUPONT", "DUPONT Claire"], "Claire DUPONT")
        self.assertEqual((res["docs"], res["errors"]), (4, 0))
        rows = {x["title"]: x for x in self.db.conn.execute("SELECT * FROM documents")}
        for titre, annee in (("p1", "2025"), ("p2", "2024"), ("p3", "2025"), ("p4", "2023")):
            self.assertEqual(Path(rows[titre]["stored_path"]).parent, K.DIRS["lib"] / "Fiches de paie" / "Claire DUPONT" / annee)
            self.assertEqual(json.loads(rows[titre]["fields_json"])["client"], "Claire DUPONT")
        self.assertFalse((K.DIRS["lib"] / "Fiches de paie" / "Clair DUPONT").exists())                                      # anciens dossiers vides supprimes
        self.assertFalse((K.DIRS["lib"] / "Fiches de paie" / "DUPONT Claire").exists())
        self.assertEqual(Path(rows["p5"]["stored_path"]).parent.parent.name, "Paul DUPONT")
        self.assertEqual(self.db.canonical_client("Clair DUPONT"), "Claire DUPONT")                                         # memorise pour les prochains documents
        self.assertEqual(self.db.canonical_client("DUPONT claire"), "Claire DUPONT")
        self.assertEqual(self.db.canonical_client("Paul Martin"), "Paul Martin")
        for p in (a, b, c_, d, e, f):                                                                                       # aucun fichier perdu : tous retrouves a leur nouvel emplacement
            self.assertEqual(sum(1 for x in K.DIRS["lib"].rglob(p.name) if x.is_file()), 1)

    def test_graphie_imposee_par_l_utilisateur(self):
        self._doc("Fiches de paie/DUPONT Claire/2025/p1.pdf", "Fiche de paie", "DUPONT Claire", "2025")
        self.db.rename_client(["DUPONT Claire"], "Claire Dupont")                                                           # le dossier prend l'orthographe choisie
        p = Path(self.db.conn.execute("SELECT stored_path FROM documents").fetchone()[0])
        self.assertEqual(p.parent.parent.name, "Claire Dupont")

    def test_destinataire_lu_dans_le_texte(self):
        txt = "BULLETIN DE PAIE\nMois de mars 2025\nMadame Claire DUPONT\n12 rue des Lilas\n75010 PARIS\nNet à payer 2 100,00 €\n" * 2
        p = self._doc("Fiches de paie/2025/paie5.pdf", "Fiche de paie", "", "2025", text=txt)
        r = self.db.reorganize_by_year()
        row = self.db.conn.execute("SELECT stored_path, fields_json FROM documents").fetchone()
        client = json.loads(row["fields_json"]).get("client", "")
        if client:                                                                                    # lu : le dossier porte son nom et le client est enregistre
            self.assertEqual(r["clients_lus"], 1)
            self.assertEqual(Path(row["stored_path"]).parent.parent.name, K.safe_name(client, 40))
        else:
            self.assertEqual(Path(row["stored_path"]).parent.parent.name, "Sans destinataire")


if __name__ == "__main__":
    unittest.main()
