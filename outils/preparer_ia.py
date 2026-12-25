# -*- coding: utf-8 -*-
"""Charge le moteur OCR IA (RapidOCR) une fois pour telecharger ses modeles : ils sont ensuite embarques par build_exe.bat."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core


def main():
    if not core.ai_installed():
        print("RapidOCR / onnxruntime non installes (pip install -r requirements.txt)")
        return 1
    eng = core.get_ai_engine()
    if eng is None:
        print("IA indisponible :", core._AI.get("error") or "voir Archiveo.log")
        return 1
    try:
        import numpy as np
        eng(np.full((64, 256, 3), 255, dtype="uint8"))
    except Exception as e:
        print("Test d'inference : avertissement :", e)
    print("IA prete :", core._AI["label"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
