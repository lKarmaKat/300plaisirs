"""Étape 4b — Seconde passe : un appel court par recommandation (créateur, avis, recommandeur).

Constat : le LLM local remplit mal les champs secondaires quand on lui demande tout d'un coup
(creator_raw toujours null, avis toujours « positif »). Posées seules, les questions marchent.

Sans --run : plan seulement. Usage :
  python affiner.py --run [--model qwen3:14b] [ids...]
Lit data/extractions/<modèle>/NNNN.json ; écrit data/extractions/<modèle>_affine/NNNN.json.
"""
import argparse, json, sys
from pathlib import Path
import requests, yaml
from utils import ecrire_json
from typing import Literal, Optional
from pydantic import BaseModel
from extract import appeler_json, DATA, EX  # noqa

sys.stdout.reconfigure(encoding="utf-8")


class Precision(BaseModel):
    creator_raw: Optional[str] = None
    avis: Literal["positif", "negatif", "mitige"]
    recommandeur: Optional[Literal["Etienne", "Camille", "Clément"]] = None


CONSIGNE = """Voici un extrait du podcast « 300% Plaisir » (transcription automatique, chaque ligne est « [secondes] (voix détectée) texte »).
On s'intéresse à : « {titre} » (type : {kind}).
Réponds uniquement d'après l'extrait :
- creator_raw : l'auteur, réalisateur, artiste ou créateur de « {titre} » SI son nom est dit dans l'extrait (par exemple « un essai d'Alice Zeniter »), sinon null.
- avis : l'avis de la personne sur « {titre} » : positif (aime, conseille), negatif (dit que c'est nul, mauvais, décevant) ou mitige.
- recommandeur : qui parle de « {titre} » parmi Etienne, Camille, Clément. Appuie-toi sur la voix détectée, et sur le texte si un prénom est dit ; null si incertain."""


def contexte(ep, t0):
    tr = json.loads((DATA / "transcripts" / f"{ep}.json").read_text(encoding="utf-8"))["segments"]
    segs = [s for s in json.loads((DATA / "segments" / f"{ep}.json").read_text(encoding="utf-8")) if s["speaker"] != "autre"]
    def qui(t):
        return next((s["speaker"] for s in segs if s["t_start"] - 1 <= t < s["t_end"] + 1), "?")
    return "\n".join(f"[{int(s['start'])}] ({qui((s['start']+s['end'])/2)}) {s['text']}"
                     for s in tr if t0 - 40 <= s["start"] < t0 + 90)


def _norm(x):
    import re, unicodedata
    x = unicodedata.normalize("NFKD", x.lower())
    x = "".join(c for c in x if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", x.replace("'", " ")).split())


def nettoyer(prec: dict, ctx: str) -> dict:
    """« null »/« inconnu » -> None ; un créateur n'est gardé que si tous ses mots sont dans l'extrait."""
    c = prec.get("creator_raw")
    if c is not None and (c.strip().lower() in ("", "null", "none", "inconnu", "n/a")):
        c = None
    ok = None
    if c is not None:
        mots = [m for m in _norm(c).split() if m not in ("et", "de", "la", "le", "du", "des")]
        ref = set(_norm(ctx).split())
        ok = bool(mots) and all(m in ref for m in mots)
        if not ok:
            prec["creator_rejete"] = c
            c = None
    prec["creator_raw"] = c
    return prec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--model", default=EX["modele"])
    a = ap.parse_args()
    src = DATA / "extractions" / a.model.replace(":", "_")
    dst = DATA / "extractions" / (a.model.replace(":", "_") + "_affine")
    dst.mkdir(exist_ok=True)
    fichiers = [src / f"{i}.json" for i in a.ids] if a.ids else sorted(src.glob("*.json"))
    n = sum(len(b["sortie"]["recommandations"]) for f in fichiers for b in json.loads(f.read_text(encoding="utf-8"))["blocs"].values())
    print(f"{len(fichiers)} épisode(s), {n} appels courts (~1000 tokens chacun) avec {a.model}")
    if not a.run:
        return print("(plan seulement : --run pour lancer)")
    for f in fichiers:
        d = json.loads(f.read_text(encoding="utf-8"))
        out = dst / f.name
        for b in d["blocs"].values():
            for r in b["sortie"]["recommandations"]:
                p = CONSIGNE.format(titre=r["title_raw"], kind=r["kind"]) + "\n\nEXTRAIT :\n" + contexte(d["episode"], r["t_start"])
                try:
                    r["precision"] = nettoyer(appeler_json(a.model, p, Precision), p)
                except Exception as e:
                    r["precision"] = {"erreur": str(e)}
        ecrire_json(out, d, indent=1)
        print(f.stem, "ok")


if __name__ == "__main__":
    main()
