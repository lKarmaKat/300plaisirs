"""Étape 8 — Applique les décisions et produit la liste finale des recommandations.

Priorité : décision humaine (data/relecture/decisions.json) > verdict de l'agent en confiance HAUTE >
pipeline brut quand aucun contrôle n'a rien relevé. Les cas restants (agent moyenne/basse, oublis, suppressions
seulement proposées) ne sont PAS publiés : statut « en_attente ».
Sortie : data/final/recommandations.json  {genere, stats, recommandations:[publiées], en_attente:[...]}.
Idempotent, sans LLM : on peut le relancer à chaque avancée de la relecture.
"""
import json, sys, time
from pathlib import Path
import yaml
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
DATA = Path(cfg["ingest"]["data_dir"])
DECALAGE_PUB_S = cfg.get("publication", {}).get("decalage_pub_s", 70)


def charger(chemin, defaut):
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else defaut


def main():
    decisions = charger(DATA / "relecture" / "decisions.json", {})
    verdicts = charger(DATA / "pretraitement" / "verdicts_agent.json", {})
    eps = {e["id"]: e for e in json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))}
    publiees, attente = [], []
    stats = {"humain": 0, "agent": 0, "pipeline": 0, "supprimees": 0, "en_attente": 0}

    for f in sorted((DATA / "validation").glob("0*.json")):
        ep = f.stem
        e = eps.get(ep, {})
        norm = {(n["title_raw"], n["t_start"]): n for n in charger(DATA / "normalized" / f.name, {"recommandations": []})["recommandations"]}
        for r in json.loads(f.read_text(encoding="utf-8"))["recommandations"]:
            cid = f"{ep}|{r['t_start']}|{r['title_raw']}"
            n = norm.get((r["title_raw"], r["t_start"]), {})
            d, v = decisions.get(cid), verdicts.get(cid)
            avis0 = (r.get("precision") or {}).get("avis") or r.get("avis") or "positif"
            base = {"id": cid, "episode": ep, "episode_titre": e.get("titre"), "date": e.get("date"), "guid": e.get("guid"),
                    "recommandeur": r.get("recommandeur") or r.get("speaker_hint"), "kind": r["kind"],
                    "resume": r.get("why"), "citation": r["quote"] if r.get("quote_ok") else None,
                    "t_titre": r.get("t_titre") if r.get("t_titre") is not None else r["t_start"]}
            base["t_affiche"] = round(base["t_titre"] + DECALAGE_PUB_S)

            if d:  # décision humaine
                if d["action"] == "ecarter":
                    stats["supprimees"] += 1
                    continue
                rec = {**base, "titre_fr": d.get("titre_fr") or r["title_raw"], "titre_original": d.get("titre_original") or d.get("titre_fr") or r["title_raw"],
                       "createur": d.get("createur"), "annee": d.get("annee") or None, "kind": d.get("kind") or r["kind"],
                       "avis": d.get("avis") or avis0, "source_decision": "humain"}
                stats["humain"] += 1
            elif v and v["confiance"] == "haute":
                if v["action"] == "supprimer":
                    stats["supprimees"] += 1
                    continue
                rec = {**base, "titre_fr": v["titre"], "titre_original": v.get("titre_original") or v["titre"], "createur": v.get("createur"),
                       "annee": v.get("annee"), "kind": v["kind"], "avis": v["avis"], "source_decision": "agent"}
                stats["agent"] += 1
            elif v:  # agent moyenne/basse : en attente de ta relecture
                attente.append({**base, "titre_fr": v["titre"], "createur": v.get("createur"), "annee": v.get("annee"),
                                "avis": v["avis"], "proposition_agent": v["action"], "confiance_agent": v["confiance"], "raison": v["raison"]})
                stats["en_attente"] += 1
                continue
            else:  # aucun contrôle n'a rien relevé : pipeline brut
                titre = n.get("title_clean") if n.get("statut") in ("resolu", "alias_manuel") else r["title_raw"]
                rec = {**base, "titre_fr": titre, "titre_original": titre, "createur": r.get("creator_raw") or (r.get("precision") or {}).get("creator_raw"),
                       "annee": n.get("annee") or r.get("year"), "avis": avis0, "source_decision": "pipeline"}
                stats["pipeline"] += 1
            publiees.append(rec)

    publiees.sort(key=lambda x: (x["episode"], x["t_titre"]))
    DATA.joinpath("final").mkdir(exist_ok=True)
    ecrire_json(DATA / "final" / "recommandations.json", {"genere": time.strftime("%Y-%m-%d %H:%M:%S"), "decalage_pub_s": DECALAGE_PUB_S,
                "stats": stats, "recommandations": publiees, "en_attente": attente}, indent=1)
    print(f"{len(publiees)} recommandations publiables ; {len(attente)} en attente ; {stats['supprimees']} supprimées.")
    print("Origine des publiables :", {k: stats[k] for k in ("humain", "agent", "pipeline")})


main()
