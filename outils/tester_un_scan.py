# -*- coding: utf-8 -*-
"""Teste le mode vieux scans sur UN PDF : qualite de lecture (brut / nettoye / noir et blanc) + apercus PNG dans Data/Temp.
Usage : py -3 outils/tester_un_scan.py fichier.pdf"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core


def main():
    if len(sys.argv) < 2:
        print("Usage : py -3 outils/tester_un_scan.py fichier.pdf")
        return 1
    if not core.ocr_possible():
        print("Aucun moteur OCR : installez l'IA (pip install rapidocr onnxruntime) ou copiez fra.traineddata dans Data/tessdata")
        return 1
    print("Moteur OCR :", core.ocr_engine_label())
    doc = core.fitz.open(sys.argv[1])
    page = doc[0]
    gray = core.render_gray(page)
    out = core.DIRS["tmp"]
    gray.save(out / "test_1_brut.png")
    raw = core.ocr_pack(gray, "brut")
    print(f"Brut                    : qualite {raw['score']:.0%}")
    g, angle = core.enhance(gray, binarize=False)
    g.save(out / "test_2_nettoye.png")
    r1 = core.ocr_pack(g, "nettoye")
    print(f"Nettoye (redresse {angle:+.1f} deg) : qualite {r1['score']:.0%}")
    b, _ = core.enhance(gray, binarize=True, angle=angle)
    b.save(out / "test_3_noir_blanc.png")
    r2 = core.ocr_pack(b, "noir et blanc")
    print(f"Noir et blanc           : qualite {r2['score']:.0%}")
    res = core.scan_page(page, "always")
    print(f"\nChoix du logiciel (mode toujours) : {res['method']} - qualite {res['score']:.0%}")
    print(f"Seuils : bon >= {core.GOOD_OCR:.0%}, a verifier < {core.LOW_OCR:.0%}")
    print(f"Apercus enregistres dans : {out}")
    print("\n--- Debut du texte lu ---\n" + res["text"][:600])
    return 0


if __name__ == "__main__":
    sys.exit(main())
