# -*- coding: utf-8 -*-
"""Cree le paquet de mise a jour : publication/Archiveo_<version>.zip + publication/update.json
Usage : py -3 outils/creer_mise_a_jour.py [URL_DE_BASE_HTTPS]"""
import sys, re, json, zipfile, hashlib, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "Archiveo_Application"
OUT = ROOT / "publication"


def main():
    base = (sys.argv[1].strip() if len(sys.argv) > 1 else "")
    if not (APP / "Archiveo.exe").exists():
        print("ERREUR : Archiveo_Application\\Archiveo.exe introuvable. Lancez d'abord build_exe.bat")
        return 1
    version = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "core.py").read_text(encoding="utf-8")).group(1)
    notes = ""
    ch = ROOT / "CHANGELOG.md"
    if ch.exists():
        m = re.search(r"^##\s+.*?\n(.*?)(?=^##\s|\Z)", ch.read_text(encoding="utf-8"), re.S | re.M)
        notes = m.group(1).strip() if m else ""
    OUT.mkdir(exist_ok=True)
    zname = f"Archiveo_{version}.zip"
    zpath = OUT / zname
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(APP.rglob("*")):
            rel = p.relative_to(APP)
            if p.is_dir() or rel.parts[0] == "Data" or rel.name == "Archiveo.log":
                continue
            z.write(p, rel.as_posix())
    h = hashlib.sha256()
    with open(zpath, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    manifest = {"version": version, "sha256": h.hexdigest(), "taille": zpath.stat().st_size, "notes": notes,
                "date": datetime.date.today().isoformat()}
    manifest["url" if base else "fichier"] = (base.rstrip("/") + "/" + zname) if base else zname
    (OUT / "update.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK : {zpath}  ({zpath.stat().st_size / 1048576:.1f} Mo)")
    print(f"OK : {OUT / 'update.json'}  (version {version})")
    print("Publiez ces DEUX fichiers au meme endroit (site HTTPS, GitHub Releases, dossier partage...).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
