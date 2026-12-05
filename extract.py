"""Étape 4 — Extraction des recommandations avec un LLM local (Ollama).

SANS --run : affiche seulement le plan (blocs, tokens estimés). Aucun appel au LLM.
Usage :
  python extract.py                      # plan sur les pilotes
  python extract.py 0050 0090 --run      # lance réellement
  python extract.py --pilotes --run --model qwen3:14b
  --force : refait les blocs déjà faits
"""
import argparse, json, sys, time
from pathlib import Path
from typing import Literal, Optional

import requests, yaml
from utils import ecrire_json
from pydantic import BaseModel, Field

sys.stdout.reconfigure(encoding="utf-8")
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
DATA = Path(cfg["ingest"]["data_dir"])
EX = cfg["extract"]


class Reco(BaseModel):
    title_raw: str
    kind: Literal["bd", "film", "serie", "livre", "musique", "jeu_video", "podcast", "spectacle", "produit", "autre"]
    creator_raw: Optional[str] = None
    year: Optional[int] = None
    avis: Literal["positif", "negatif", "mitige"] = "positif"
    why: str = Field(max_length=300)
    quote: str
    t_start: float
    speaker_hint: Optional[str] = None


class Sortie(BaseModel):
    recommandations: list[Reco]


def blocs(ep: str) -> list[dict]:
    """Découpe l'épisode en blocs d'appel : un segment long = un bloc ; les segments courts
    consécutifs (discussion à deux) sont fusionnés, chaque ligne gardant l'étiquette de voix."""
    tr = json.loads((DATA / "transcripts" / f"{ep}.json").read_text(encoding="utf-8"))["segments"]
    segs = [s for s in json.loads((DATA / "segments" / f"{ep}.json").read_text(encoding="utf-8"))
            if s["speaker"] != "autre"]
    groupes, cur = [], []
    for s in segs:
        if s["t_end"] - s["t_start"] >= EX["segment_long_s"]:
            if cur:
                groupes.append(cur); cur = []
            groupes.append([s])
        else:
            cur.append(s)
    if cur:
        groupes.append(cur)

    def qui(t):
        return next((s["speaker"] for s in segs if s["t_start"] - 1 <= t < s["t_end"] + 1), None)

    out = []
    for i, g in enumerate(groupes):
        a, b = g[0]["t_start"], g[-1]["t_end"]
        lignes = []
        for t in tr:
            mid = (t["start"] + t["end"]) / 2
            if a - 1 <= mid < b + 1:
                lignes.append(f"[{int(t['start'])}] ({qui(mid) or '?'}) {t['text']}")
        texte = "\n".join(lignes)
        out.append({"bloc": i, "t_start": a, "t_end": b,
                    "speakers": sorted({s["speaker"] for s in g}), "texte": texte,
                    "tokens_est": int(len(texte) / 3.5)})
    return out


def _mots(s: str) -> str:
    import re, unicodedata
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s.replace("'", " ")).split())


def controler_citations(sortie: dict, texte: str) -> None:
    """Ajoute quote_ok : la citation est-elle mot pour mot dans le texte et de 25 mots maximum ?"""
    ref = _mots(texte)
    for r in sortie["recommandations"]:
        r["quote_ok"] = bool(_mots(r["quote"]) in ref and len(r["quote"].split()) <= 25)


def appeler(modele: str, systeme: str, texte: str) -> dict:
    r = requests.post(f"{EX['ollama_url']}/api/chat", timeout=EX["timeout_s"], json={
        "model": modele, "stream": False, "think": False,
        "format": Sortie.model_json_schema(),
        "options": {"num_ctx": EX["num_ctx"], "num_predict": EX["num_predict"], "temperature": EX["temperature"]},
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": texte}],
    })
    r.raise_for_status()
    j = r.json()
    sortie = Sortie.model_validate_json(j["message"]["content"]).model_dump()
    controler_citations(sortie, texte)
    return {"sortie": sortie,
            "prompt_tokens": j.get("prompt_eval_count"), "gen_tokens": j.get("eval_count"),
            "secondes": round(j.get("total_duration", 0) / 1e9, 1)}


def appeler_json(modele: str, prompt: str, schema_cls) -> dict:
    """Appel court avec sortie JSON contrainte par un schéma pydantic."""
    r = requests.post(f"{EX['ollama_url']}/api/chat", timeout=EX["timeout_s"], json={
        "model": modele, "stream": False, "think": False, "format": schema_cls.model_json_schema(),
        "options": {"num_ctx": EX["num_ctx"], "num_predict": 512, "temperature": 0.1},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return schema_cls.model_validate_json(r.json()["message"]["content"]).model_dump()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--pilotes", action="store_true")
    ap.add_argument("--run", action="store_true", help="lance réellement le LLM")
    ap.add_argument("--model", default=EX["modele"])
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    eps = json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))
    ids = a.ids or [e["id"] for e in eps if e["type"] == "minizode" and e["bonus_num"] in set(cfg["pilotes"])]
    systeme = Path("prompts/extract_system.md").read_text(encoding="utf-8")
    dossier = DATA / "extractions" / a.model.replace(":", "_")
    dossier.mkdir(parents=True, exist_ok=True)
    sys_tok = int(len(systeme) / 3.5)

    total_appels = total_in = 0
    plan = {}
    for ep in ids:
        b = blocs(ep)
        plan[ep] = b
        n_in = sum(x["tokens_est"] + sys_tok for x in b)
        total_appels += len(b); total_in += n_in
        print(f"{ep} : {len(b)} appel(s), ~{n_in} tokens en entrée | " +
              " ; ".join(f"{x['t_start']:.0f}-{x['t_end']:.0f}s {'+'.join(x['speakers'])}" for x in b))
    print(f"TOTAL : {total_appels} appels, ~{total_in} tokens en entrée, modèle {a.model}, "
          f"num_ctx {EX['num_ctx']}, num_predict max {EX['num_predict']}")
    if not a.run:
        print("(plan seulement : ajoute --run pour lancer le LLM)")
        return

    for ep in ids:
        sortie = dossier / f"{ep}.json"
        res = json.loads(sortie.read_text(encoding="utf-8")) if sortie.exists() else {"episode": ep, "model": a.model, "blocs": {}}
        for b in plan[ep]:
            k = str(b["bloc"])
            if k in res["blocs"] and not a.force:
                continue
            try:
                r = appeler(a.model, systeme, b["texte"])
            except Exception as err:
                print(f"{ep} bloc {k} : ERREUR {err}")
                continue
            res["blocs"][k] = {"t_start": b["t_start"], "t_end": b["t_end"], "speakers": b["speakers"], **r}
            ecrire_json(sortie, res, indent=1)
            print(f"{ep} bloc {k} : {len(r['sortie']['recommandations'])} reco, {r['secondes']}s")


if __name__ == "__main__":
    main()
