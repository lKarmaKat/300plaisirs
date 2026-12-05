"""Prépare les lots de relecture pour des agents Claude (un fichier texte par lot, ~25 cas).

Chaque cas contient tout le nécessaire : titre entendu, type, avis détecté, candidats des bases, années repérées,
extrait de transcription (avec qui parle). L'agent écrit ses verdicts dans data/pretraitement/agent/lot_NN.json.
Usage : python preparer_lots.py [--taille 25]
Le lot 00 est un lot de calibration : les cas déjà tranchés à la main + un échantillon varié.
"""
import argparse, json, sys
from pathlib import Path
from pretraiter import contexte
from relecture import charger_cas, lire_decisions

sys.stdout.reconfigure(encoding="utf-8")
DOSSIER = Path("data/pretraitement/lots")


def bloc(c: dict) -> str:
    cands = "\n".join(f"    {i}. {s['titre']} ({s.get('annee') or '?'}) — {s.get('extra') or ''} [{s['source']}]"
                      for i, s in enumerate(c["suggestions"])) or "    (aucun)"
    annees = "; ".join(f"{a['annee']} : «{a['extrait']}»" for a in c.get("annees_texte", [])) or "aucune"
    t = int(c["t"])
    return f"""### CAS {c['id']}
- entendu : « {c['brut']} » | type : {c['kind']} | avis détecté : {c.get('avis') or '?'} | recommandeur : {c.get('qui') or '?'} | titre dit à {t//60}:{t%60:02d}
- artiste/auteur détecté : {c.get('createur') or 'aucun'} | statut base : {c['statut']}
- années repérées : {annees}
- candidats :
{cands}
- extrait :
{contexte(c)}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--taille", type=int, default=25)
    a = ap.parse_args()
    cas = [c for c in charger_cas() if c["type"] == "reco"]
    dec = lire_decisions()
    tranches = [c for c in cas if c["id"] in dec]
    autres = [c for c in cas if c["id"] not in dec]
    pas = max(1, len(autres) // 16)
    calib = tranches + autres[::pas][: 23 - len(tranches)]
    ids_calib = {c["id"] for c in calib}
    reste = [c for c in autres if c["id"] not in ids_calib]
    lots = [calib] + [reste[i:i + a.taille] for i in range(0, len(reste), a.taille)]
    DOSSIER.mkdir(parents=True, exist_ok=True)
    for f in DOSSIER.glob("lot_*.md"):
        f.unlink()
    for n, lot in enumerate(lots):
        txt = f"# Lot {n:02d} — {len(lot)} cas\n\n" + "\n".join(bloc(c) for c in lot)
        (DOSSIER / f"lot_{n:02d}.md").write_text(txt, encoding="utf-8")
        print(f"lot_{n:02d}.md : {len(lot)} cas, ≈ {len(txt)//3.5:,.0f} tokens")


main()
