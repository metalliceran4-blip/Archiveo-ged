# -*- coding: utf-8 -*-
"""Génère la page publique de téléchargement d'Archiveo (GitHub Pages) : site/index.html.
Utilisé par la publication automatique. Usage : python outils/generer_site.py [dossier_de_sortie]"""
import html
import os
import re
import sys
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import notes_version  # noqa: E402


def page(slug, ver, notes_txt, today=None):
    today = today or datetime.date.today()
    base = f"https://github.com/{slug}/releases"
    setup = f"{base}/latest/download/Archiveo_Setup_{ver}.exe"
    portable = f"{base}/latest/download/Archiveo_{ver}.zip"
    items = "".join(f"<li>{html.escape(l.lstrip('-* ').strip())}</li>" for l in notes_txt.split("---")[0].strip().splitlines() if l.strip())
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Archiveo - GED personnelle Windows</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#eef3f6;color:#1f2d3a;margin:0}}
main{{max-width:760px;margin:0 auto;padding:40px 20px}}
h1{{margin:0 0 6px;font-size:2.2em}} .sub{{color:#6b7c8a;margin-bottom:28px}}
.card{{background:#fff;border:1px solid #dbe4ea;border-radius:12px;padding:22px;margin-bottom:18px}}
a.btn{{display:inline-block;background:#0e8fa3;color:#fff;text-decoration:none;padding:14px 26px;border-radius:10px;font-weight:600;font-size:1.1em}}
a.btn2{{display:inline-block;color:#0e8fa3;text-decoration:none;margin-left:16px}}
small{{color:#6b7c8a}} li{{margin:4px 0}}
</style></head><body><main>
<h1>Archiveo</h1><div class="sub">Votre GED personnelle pour Windows : classement automatique, OCR des vieux scans, durées de conservation, échéances.</div>
<div class="card"><h2>Version {html.escape(ver)}</h2>
<p><a class="btn" href="{setup}">⬇ Télécharger l'installateur Windows</a><a class="btn2" href="{portable}">version portable (ZIP)</a></p>
<p><small>Publiée le {today:%d/%m/%Y}. Les logiciels déjà installés proposent cette mise à jour au démarrage ; votre dossier Data n'est jamais modifié.</small></p></div>
<div class="card"><h2>Nouveautés</h2><ul>{items}</ul><p><a href="{base}">Toutes les versions</a></p></div>
<div class="card"><h2>Installation</h2><ol><li>Lancez <b>Archiveo_Setup_{html.escape(ver)}.exe</b> (aucun droit administrateur requis).</li>
<li>Si Windows affiche « SmartScreen », cliquez sur <i>Informations complémentaires</i> puis <i>Exécuter quand même</i> (programme non signé).</li>
<li>Vérification possible : l'empreinte SHA-256 de chaque fichier est dans <a href="{base}/latest/download/SHA256SUMS.txt">SHA256SUMS.txt</a>.</li></ol></div>
</main></body></html>"""


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site"
    out.mkdir(parents=True, exist_ok=True)
    slug = os.environ.get("GITHUB_REPOSITORY", "UTILISATEUR/Archiveo")
    ver = notes_version.version()
    (out / "index.html").write_text(page(slug, ver, notes_version.notes(ver)), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Page générée : {out / 'index.html'} (version {ver}, dépôt {slug})")


if __name__ == "__main__":
    main()
