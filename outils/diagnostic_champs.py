# -*- coding: utf-8 -*-
"""Explique les champs lus dans UN PDF : dates (avec leur note et leur contexte), emetteurs, numeros, montants, type.
Usage : py -3 outils/diagnostic_champs.py fichier.pdf   (ou tester_champs.bat)
Le resultat est enregistre dans Data/Temp/diagnostic_champs.txt : envoyez-le pour faire corriger une lecture."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core


def main():
    if len(sys.argv) < 2:
        print("Usage : py -3 outils/diagnostic_champs.py fichier.pdf")
        return 1
    db = core.Database()
    db.templates()
    res = core.analyze_pdf(sys.argv[1], db.templates(), known_issuers=db.known_issuers())
    text = res["text"]
    out = [f"Fichier : {sys.argv[1]}", f"Statut : {res['status']} | style : {res['cand_name'] or '-'} ({res['cand_score']:.0%}) {res['score_detail']}", "",
           f"Type : {res['doc_type']} | Emetteur : {res['issuer']} | Numero : {res['number']} | Valeur : {res['amount']}",
           f"Date retenue : {res['date'] or '-'}  ->  {res.get('date_reason', '')}", "", "Dates trouvees (note, libelle, contexte) :"]
    tid = res.get("template_id") or res.get("cand_id")
    hh, aa = core.hints_for(tid, res.get("issuer")), core.hints_for(tid, res.get("issuer"), anti=True)
    for d in core.find_dates(text, hints=hh or None, anti=aa or None)[:12]:
        when = d["iso"] or (d["month"] + "/" + d["year"])
        tags = (" [libelle appris]" if d.get("hint") else "") + (" [libelle ecarte]" if d.get("anti") else "") + (" [impression/import]" if d.get("recent") or d.get("stamp") else "")
        out.append(f"  {when:>10}  note {d['score']:+.1f}  libelle={d.get('label') or '-'!r}  contexte={d.get('ctx') or '-'!r}{tags}")
    out += ["", "Emetteurs :"] + [f"  {n}  ({s:.1f})" for n, s in core.find_issuers(text, db.known_issuers())[:6]]
    out += ["", "Numeros :"] + [f"  {v}  ({s:.1f})" for v, s in core.find_numbers(text)[:6]]
    out += ["", "Valeurs :"] + [f"  {v}  ({s:.1f})  {c.strip()[:60]!r}" for v, s, c in core.find_amounts(text)[:6]]
    out += ["", "--- Debut du texte lu ---", text[:1500]]
    dest = core.DIRS["tmp"] / "diagnostic_champs.txt"
    dest.write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out[:40]))
    print(f"\nRapport complet : {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
