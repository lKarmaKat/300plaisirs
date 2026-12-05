"""Étape 5 — Validation : attribue un score de confiance et des drapeaux à chaque recommandation,
et signale les passages où une recommandation a probablement été oubliée.

Écrit data/validation/NNNN.json et data/validation/review_queue.json (ce que l'humain doit relire).
Usage : python valider.py [ids...]
"""
import json, re, sys
from pathlib import Path
import yaml
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
DATA = Path(cfg["ingest"]["data_dir"])
MODELE = cfg["extract"]["modele"].replace(":", "_")

PUB = re.compile(r"podcast club|heure de la pr[ée]sidentielle|s[ée]lection acast|acast", re.I)

# Phrases qui annoncent presque toujours une recommandation (pour détecter les oublis)
INDICES = re.compile(r"je (vous )?(recommande|conseille)|coup de c(œ|oe)ur|j'ai (adoré|kiffé|trop aimé|aimé)|"
                     r"je kiffe|à (voir|lire|écouter|regarder) absolument|foncez|ça m'a fait plaisir|"
                     r"je vous en parle|je voulais vous parler", re.I)


def _cle(x: str) -> str:
    import unicodedata
    x = unicodedata.normalize("NFKD", x.lower())
    x = "".join(c for c in x if not unicodedata.combining(c))
    return re.sub(r"[^\w]", "", x)


def titre_dit_a(mots, titre: str, t_hint: float):
    """Instant (s) où le titre est prononcé, par recherche floue dans les mots horodatés,
    dans la fenêtre [t_hint - 90 s ; t_hint + 240 s]. Renvoie None si introuvable."""
    from rapidfuzz import fuzz
    cible = _cle(titre)
    n = max(1, len(titre.split()))
    meilleur = None
    for i in range(len(mots)):
        t0 = mots[i][1]
        if not (t_hint - 90 <= t0 <= t_hint + 240):
            continue
        for L in {max(1, n - 1), n, n + 1}:
            fen = mots[i:i + L]
            if len(fen) < L:
                continue
            sc = fuzz.ratio("".join(w for w, _ in fen), cible)
            if sc >= 85 and (meilleur is None or sc > meilleur[0] + 3 or (abs(sc - meilleur[0]) <= 3 and abs(t0 - t_hint) < abs(meilleur[1] - t_hint))):
                meilleur = (sc, t0)
    return meilleur[1] if meilleur else None


def valider(ep: str):
    src = DATA / "extractions" / f"{MODELE}_affine" / f"{ep}.json"
    if not src.exists():
        return None
    d = json.loads(src.read_text(encoding="utf-8"))
    tr = json.loads((DATA / "transcripts" / f"{ep}.json").read_text(encoding="utf-8"))["segments"]
    segs = json.loads((DATA / "segments" / f"{ep}.json").read_text(encoding="utf-8"))
    eps = json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))
    meta = next(e for e in eps if e["id"] == ep)
    invite = meta["bonus_num"] is None  # bonus à invité : format différent (jeux, parodies...)
    mots = [(_cle(w["w"]), w["start"]) for seg in tr for w in seg.get("words", []) if _cle(w["w"])]
    recos = []
    blocs_vides = []
    for b in d["blocs"].values():
        if b["t_end"] - b["t_start"] > 200 and not b["sortie"]["recommandations"]:
            blocs_vides.append({"t": [round(b["t_start"]), round(b["t_end"])], "voix": b["speakers"]})
        for r in b["sortie"]["recommandations"]:
            p = r.get("precision", {})
            drap, score = [], 1.0
            def flag(nom, pen):
                nonlocal score
                drap.append(nom); score -= pen
            if not r.get("quote_ok"):
                flag("citation_non_fidele", 0.4)
            if p.get("avis", "positif") != "positif":
                flag(f"avis_{p.get('avis')}", 0.25)
            if p.get("creator_rejete"):
                flag("createur_absent_du_texte", 0.15)
            reco = p.get("recommandeur")
            if reco and r.get("speaker_hint") and reco != r["speaker_hint"]:
                flag("recommandeur_incoherent", 0.35)
            if reco is None and r.get("speaker_hint") is None:
                flag("recommandeur_inconnu", 0.3)
            vox = [s["speaker"] for s in segs if s["t_start"] - 1 <= r["t_start"] < s["t_end"] + 1]
            if vox and len(b["speakers"]) == 1 and reco and vox[0] != reco:
                flag("voix_differente_du_texte", 0.35)
            if PUB.search(r["title_raw"]) or any(s["speaker"] == "autre" and s["t_start"] - 1 <= r["t_start"] < s["t_end"] + 1 for s in segs):
                flag("publicite_probable", 0.6)
            if invite:
                flag("episode_invite_format_different", 0.5)
            if len(r["title_raw"].split()) > 7:
                flag("titre_trop_long", 0.2)
            if r["kind"] == "autre":
                flag("type_autre", 0.1)
            td = titre_dit_a(mots, r["title_raw"], r["t_start"])
            recos.append({**r, "episode": ep, "t_titre": round(td, 1) if td is not None else None, "recommandeur": reco or r.get("speaker_hint"),
                          "confiance": round(max(score, 0), 2), "drapeaux": drap})
    # doublons dans l'épisode : on fusionne (on garde l'entrée la plus sûre, on note le nombre de mentions)
    groupes = {}
    for r in recos:
        k = re.sub(r"[^a-z0-9]", "", r["title_raw"].lower().replace("the", ""))
        groupes.setdefault(k, []).append(r)
    recos = []
    for g in groupes.values():
        best = max(g, key=lambda x: x["confiance"])
        best["mentions"] = len(g)
        if len(g) > 1:
            best["drapeaux"].append(f"fusionne_{len(g)}_mentions")
            best["recommandeurs_mentions"] = sorted({x["recommandeur"] for x in g if x["recommandeur"]})
        recos.append(best)
    recos.sort(key=lambda r: r["t_start"])
    # oublis probables : indice de recommandation sans reco extraite à ±150 s
    ts = [r["t_start"] for r in recos]
    parole = [s for s in segs if s["speaker"] != "autre"]
    oublis = []
    for t in tr:
        if INDICES.search(t["text"]) and any(s["t_start"] <= t["start"] < s["t_end"] for s in parole):
            if not any(abs(t["start"] - x) < 150 for x in ts):
                oublis.append({"t": round(t["start"]), "texte": t["text"][:200]})
    # problèmes de découpage
    rev_seg = json.loads((DATA / "review_queue.json").read_text(encoding="utf-8")).get(ep, []) if (DATA / "review_queue.json").exists() else []
    return {"episode": ep, "recommandations": recos, "oublis_probables": oublis, "blocs_longs_sans_reco": blocs_vides, "alertes_decoupage": rev_seg}


def main():
    hors = {e["id"] for e in json.loads((DATA / "episodes.json").read_text(encoding="utf-8")) if e["type"] != "minizode"}
    ids = sys.argv[1:] or [p.stem for p in sorted((DATA / "extractions" / f"{MODELE}_affine").glob("*.json")) if p.stem not in hors]
    (DATA / "validation").mkdir(exist_ok=True)
    queue, nb, nb_ok = {}, 0, 0
    for ep in ids:
        v = valider(ep)
        if not v:
            continue
        ecrire_json(DATA / "validation" / f"{ep}.json", v, indent=1)
        nb += len(v["recommandations"])
        bons = [r for r in v["recommandations"] if r["confiance"] >= 0.8]
        nb_ok += len(bons)
        douteux = [r for r in v["recommandations"] if r["confiance"] < 0.8]
        if douteux or v["oublis_probables"] or v["alertes_decoupage"] or v["blocs_longs_sans_reco"]:
            queue[ep] = {"douteuses": [{"titre": r["title_raw"], "t": r["t_start"], "confiance": r["confiance"], "drapeaux": r["drapeaux"]} for r in douteux],
                         "oublis_probables": v["oublis_probables"], "blocs_longs_sans_reco": v["blocs_longs_sans_reco"], "alertes_decoupage": v["alertes_decoupage"]}
        print(f"{ep} : {len(v['recommandations'])} recos, {len(bons)} sûres, {len(douteux)} à relire, "
              f"{len(v['oublis_probables'])} oubli(s) probable(s), {len(v['blocs_longs_sans_reco'])} bloc(s) long(s) sans reco" + (f", découpage : {v['alertes_decoupage']}" if v["alertes_decoupage"] else ""))
    ecrire_json(DATA / "validation" / "review_queue.json", queue, indent=1)
    print(f"TOTAL {nb} recos : {nb_ok} sûres (confiance >= 0,8), {nb - nb_ok} à relire ; {len(queue)} épisode(s) en file de revue")


if __name__ == "__main__":
    main()
