# -*- coding: utf-8 -*-
"""Tests des outils de publication (version, notes, page de téléchargement, dépôt GitHub)."""
import sys
import unittest
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "outils"))
import github_setup as gs      # noqa: E402
import generer_site            # noqa: E402
import notes_version           # noqa: E402
import tout_automatique as ta  # noqa: E402


class TestOutilsPublication(unittest.TestCase):
    def test_next_version(self):
        self.assertEqual(gs.next_version("12.6"), "12.7")
        self.assertEqual(gs.next_version("12.9"), "12.10")
        self.assertEqual(gs.next_version("12.6.1"), "12.6.2")

    def test_repo_slug(self):
        self.assertEqual(gs.repo_slug("https://github.com/dupont/Archiveo.git"), "dupont/Archiveo")
        self.assertEqual(gs.repo_slug("git@github.com:dupont/Archiveo.git"), "dupont/Archiveo")
        self.assertEqual(gs.repo_slug("/tmp/depot.git"), "")

    def test_adresse_des_mises_a_jour_ecrite(self):
        import tempfile
        old = gs.ROOT
        try:
            gs.ROOT = Path(tempfile.mkdtemp())
            self.assertTrue(gs.ecrire_adresse_mises_a_jour("dupont/Archiveo"))
            self.assertFalse(gs.ecrire_adresse_mises_a_jour("dupont/Archiveo"))
            self.assertEqual((gs.ROOT / "assets" / "update_url.txt").read_text().strip(), "https://github.com/dupont/Archiveo/releases/latest/download/update.json")
        finally:
            gs.ROOT = old

    def test_adresse_seule_sans_depot(self):
        import tempfile, io, contextlib
        old = gs.ROOT
        try:
            gs.ROOT = Path(tempfile.mkdtemp())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                gs.adresse_seule()
            self.assertIn("non configuree", buf.getvalue())
            self.assertFalse((gs.ROOT / "assets" / "update_url.txt").exists())
        finally:
            gs.ROOT = old

    def test_journal_et_etapes(self):
        import tempfile
        old_dir, old_j, old_res = ta.LOGDIR, ta.J, list(ta.RESULTATS)
        try:
            ta.LOGDIR = Path(tempfile.mkdtemp())
            ta.RESULTATS.clear()
            ta.J = ta.Journal()
            self.assertTrue(ta.etape("etape reussie", lambda: "detail"))
            self.assertFalse(ta.etape("etape en echec", lambda: (_ for _ in ()).throw(RuntimeError("boum"))))
            self.assertFalse(ta.etape("sortie de github_setup", lambda: (_ for _ in ()).throw(SystemExit("erreur gh"))))
            self.assertEqual([r[1] for r in ta.RESULTATS], [True, False, False])
            ta.J.fermer()
            txt = ta.J.path.read_text(encoding="utf-8-sig")
            self.assertIn("ECHEC : etape en echec - boum", txt)
            self.assertIn("erreur gh", txt)
            self.assertTrue((ta.LOGDIR / "Tout_Automatique_dernier.log").exists())
        finally:
            ta.LOGDIR, ta.J = old_dir, old_j
            ta.RESULTATS[:] = old_res

    def test_suivi_github_par_empreinte(self):
        import json as _json
        runs = [{"databaseId": 2, "headSha": "bbb", "status": "in_progress"}, {"databaseId": 1, "headSha": "aaa", "status": "completed"}]
        old = ta.gs.sh
        try:
            ta.gs.sh = lambda *a, **k: (0, _json.dumps(runs))
            self.assertEqual(ta.dernier_run("x/y", "aaa")["databaseId"], 1)
            self.assertIsNone(ta.dernier_run("x/y", "zzz"))
            self.assertEqual(ta.dernier_run("x/y")["databaseId"], 2)
        finally:
            ta.gs.sh = old

    def test_noms_de_depot(self):
        self.assertEqual(gs.NOMS_DEPOT[0], "Archiveo")

    def test_page_de_telechargement(self):
        html = generer_site.page("dupont/Archiveo", "12.7", "- Nouveauté A\n- Nouveauté B\n\n---\nPied", datetime.date(2026, 12, 24))
        self.assertIn("https://github.com/dupont/Archiveo/releases/latest/download/Archiveo_Setup_12.7.exe", html)
        self.assertIn("Archiveo_12.7.zip", html)
        self.assertIn("<li>Nouveauté A</li>", html)
        self.assertIn("24/12/2026", html)

    def test_notes_de_la_version(self):
        n = notes_version.notes()
        self.assertTrue(n.strip())
        self.assertIn("Data", n)


if __name__ == "__main__":
    unittest.main()
