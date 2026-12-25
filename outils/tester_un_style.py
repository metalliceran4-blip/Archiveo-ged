# -*- coding: utf-8 -*-
"""Compare UN PDF a tous vos styles connus et affiche le detail du score (logo, etiquettes, mise en page).
Usage : py -3 outils/tester_un_style.py fichier.pdf"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core


def main():
    if len(sys.argv) < 2:
        print("Usage : py -3 outils/tester_un_style.py fichier.pdf")
        return 1
    db = core.Database()
    tpls = db.templates()
    if not tpls:
        print("Aucun style connu pour le moment.")
        return 0
    src = core.fitz.open(sys.argv[1])
    rd = core.read_document(src)
    doc = core.fitz.open(rd["work_path"]) if rd["work_path"] else src
    rows = []
    for t in tpls:
        s, det = core.score_details(doc[0], rd["text"], t)
        rows.append((s, t["name"], det, int(t.get("sig_samples") or 0)))
    print(f"Seuils : reconnaissance automatique >= {core.KNOWN_THRESHOLD:.0%}, confirmation >= {core.SIMILAR_THRESHOLD:.0%}\n")
    for s, name, det, n in sorted(rows, reverse=True)[:8]:
        etat = "RECONNU" if s >= core.KNOWN_THRESHOLD else ("A CONFIRMER" if s >= core.SIMILAR_THRESHOLD else "autre style")
        print(f"{s:5.0%}  {etat:12s} {name}  ({n} confirmation(s))\n       {det}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
