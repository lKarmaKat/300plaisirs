"""Fusion des passes Haiku d'un épisode (sans appel API).

Les trois passes spécialisées (oeuvres, negatifs, sujets) sont fusionnées : deux entrées sont
« la même » si même intervenant (ou inconnu) et titre proche, ou instants proches avec un titre
un peu proche. Le nombre de votes = nombre de passes (spécialisées + « unique ») qui la voient.
Sortie : v2_claude/data/fusion/NNNN.json (entrées fusionnées + journal des fusions et des conflits).
"""
import argparse, json, os, re, unicodedata
from pathlib import Path
from rapidfuzz import fuzz

DOSSIER = Path(__file__).resolve().parent
SPEC = ["oeuvres", "negatifs", "sujets"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", s).strip()


def meme(a: dict, b: dict) -> bool:
    """Vrai si a et b désignent la même chose."""
    if "inconnu" not in (a["intervenant"], b["intervenant"]) and a["intervenant"] != b["intervenant"]:
        return False
    best = max(fuzz.token_set_ratio(norm(x), norm(y))
               for x in (a["titre"], a["titre_entendu"]) for y in (b["titre"], b["titre_entendu"]))
    if best >= 85:
        return True
    return abs(a["t"] - b["t"]) <= 25 and best >= 60


def charger(ep: str, passe: str) -> list[dict]:
    f = DOSSIER / f"data/extractions/{ep}_{passe}.json"
    if not f.exists():
        return []
    return [dict(e, passe=passe) for e in json.load(open(f, encoding="utf-8"))["entrees"]]


def fusionner(ep: str) -> dict:
    groupes, journal = [], []
    for e in sum((charger(ep, p) for p in SPEC), []):
        for g in groupes:
            if meme(g[0], e):
                g.append(e); break
        else:
            groupes.append([e])
    unique = charger(ep, "unique")
    fus = []
    for g in groupes:
        passes = sorted({e["passe"] for e in g})
        votes_unique = [u for u in unique if meme(g[0], u)]
        avis = {e["avis"] for e in g + votes_unique}
        # entrée de référence : celle de la passe dont le rôle correspond à l'avis, sinon la plus sûre
        ordre = {"haute": 0, "moyenne": 1, "basse": 2}
        ref = sorted(g, key=lambda e: (ordre[e["confiance"]], -len(e["resume"])))[0]
        r = dict(ref)
        r["passes"] = passes + (["unique"] if votes_unique else [])
        r["votes"] = len(r["passes"])
        if len(avis) > 1:
            r["conflit_avis"] = sorted(avis)
            journal.append(f"conflit d'avis sur « {r['titre']} » : {sorted(avis)} (passes {r['passes']})")
        if len(g) > 1:
            journal.append(f"fusion : {[ (e['passe'], e['titre']) for e in g ]}")
        fus.append(r)
    # ce que « unique » voit et que les passes spécialisées n'ont pas vu
    for u in unique:
        if not any(meme(f, u) for f in fus):
            r = dict(u, passes=["unique"], votes=1)
            fus.append(r)
            journal.append(f"vu seulement par « unique » : {u['titre']}")
    fus.sort(key=lambda e: e["t"])
    return {"episode": ep, "entrees": fus, "journal": journal}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episodes", nargs="*")
    a = ap.parse_args()
    eps = a.episodes or sorted({f.name[:4] for f in (DOSSIER / "data/extractions").glob("*_oeuvres.json")})
    (DOSSIER / "data/fusion").mkdir(parents=True, exist_ok=True)
    for ep in eps:
        r = fusionner(ep)
        tmp = DOSSIER / f"data/fusion/{ep}.tmp"
        tmp.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, DOSSIER / f"data/fusion/{ep}.json")
        print(f"{ep} : {len(r['entrees'])} entrées fusionnées, {len(r['journal'])} lignes de journal")


if __name__ == "__main__":
    main()
