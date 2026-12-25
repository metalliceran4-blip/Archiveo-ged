# -*- coding: utf-8 -*-
"""Extrait les notes de la version courante de CHANGELOG.md (pour le texte de la release GitHub et update.json).
Usage : python outils/notes_version.py [fichier_de_sortie]"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def version():
    return re.search(r'APP_VERSION\s*=\s*"([^"]+)"', (ROOT / "core.py").read_text(encoding="utf-8")).group(1)


def notes(ver=None):
    ver = ver or version()
    ch = ROOT / "CHANGELOG.md"
    if not ch.exists():
        return f"Archiveo {ver}"
    txt = ch.read_text(encoding="utf-8")
    m = re.search(r"^##\s+" + re.escape(ver) + r"\b.*?\n(.*?)(?=^##\s|\Z)", txt, re.S | re.M) or re.search(r"^##\s+.*?\n(.*?)(?=^##\s|\Z)", txt, re.S | re.M)
    body = (m.group(1).strip() if m else "") or f"Archiveo {ver}"
    return body + "\n\n---\nL'installateur (Archiveo_Setup) installe le logiciel ; le logiciel déjà installé propose cette mise à jour au démarrage. Votre dossier Data n'est jamais modifié."


if __name__ == "__main__":
    out = notes()
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(out, encoding="utf-8")
        print(f"Notes écrites dans {sys.argv[1]}")
    else:
        print(out)
