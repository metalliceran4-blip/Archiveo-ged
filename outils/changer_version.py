# -*- coding: utf-8 -*-
"""Change le numéro de version partout (core.py, installer.iss, README, CHANGELOG).
Usage : python outils/changer_version.py 12.7 ["Résumé de la nouveauté"]"""
import re
import sys
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sub_file(name, pattern, repl, count=1, flags=0, encoding="utf-8"):
    p = ROOT / name
    if not p.exists():
        return
    txt = p.read_text(encoding=encoding)
    new = re.sub(pattern, repl, txt, count=count, flags=flags)
    if new != txt:
        p.write_text(new, encoding=encoding, newline="")


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"\d+(\.\d+){1,3}", sys.argv[1]):
        print("Usage : python outils/changer_version.py 12.7 [\"résumé\"]")
        return 1
    v = sys.argv[1]
    resume = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] != "--auto" else "À compléter"
    auto = "--auto" in sys.argv
    sub_file("core.py", r'(APP_VERSION\s*=\s*")[^"]+(")', rf"\g<1>{v}\g<2>")
    sub_file("installer.iss", r'(#define MyVersion ")[^"]+(")', rf"\g<1>{v}\g<2>", encoding="utf-8-sig")
    sub_file("README.md", r"^# Archiveo [\d.]+", f"# Archiveo {v}", flags=re.M)
    ch = ROOT / "CHANGELOG.md"
    if ch.exists():
        txt = ch.read_text(encoding="utf-8")
        if not re.search(r"^##\s+" + re.escape(v) + r"\b", txt, re.M):
            entete = f"## {v} ({datetime.date.today():%d/%m/%Y})\n- {resume}\n"
            m = re.search(r"^##\s", txt, re.M)
            txt = (txt[:m.start()] + entete + txt[m.start():]) if m else (txt + "\n" + entete)
            ch.write_text(txt, encoding="utf-8")
            (ROOT / "assets").mkdir(exist_ok=True)
            (ROOT / "assets" / "CHANGELOG.md").write_text(txt, encoding="utf-8")
    print(f"Version {v} enregistrée." + ("" if auto else " Complétez CHANGELOG.md (ces lignes deviennent le texte de la release), puis lancez ARCHIVEO_TOUT_AUTOMATIQUE.bat"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
