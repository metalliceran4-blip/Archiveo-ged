# -*- coding: utf-8 -*-
"""Tests de non-regression sur vos propres documents.
Usage : tester_corpus.bat [dossier] [--maj]
Le dossier contient des PDF et un fichier attendu.json (cree au premier passage, a relire puis conserver).
--maj : adopte les resultats actuels comme nouvelle reference."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    folder = Path(args[0]) if args else Path(__file__).resolve().parent.parent / "Corpus"
    if not folder.is_dir():
        print(f"Dossier introuvable : {folder}\nCreez-le et copiez-y quelques PDF representatifs (factures, releves, fiches de paie...).")
        return 2
    db = core.Database()
    lines, ok, ko, new = core.run_corpus(folder, db.templates(), update="--maj" in sys.argv)
    text = f"Corpus {folder}\n{ok} conforme(s), {ko} different(s), {new} nouveau(x)\n\n" + "\n".join(lines)
    (folder / "rapport.txt").write_text(text, encoding="utf-8")
    print(text)
    return 1 if ko else 0


if __name__ == "__main__":
    sys.exit(main())
