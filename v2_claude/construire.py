"""Construit les données publiables v2 (sans appel API) à partir des fusions Haiku.

Écrit v2_claude/data/final.json (recommandations pour le site), v2_claude/deformations.md
(titres déformés par Whisper puis corrigés par Haiku) et v2_claude/a_relire.md (entrées écartées du site).
Règles : œuvres seulement sur le site (les sujets restent dans a_relire/sujets) ; intervenant connu ;
confiance haute/moyenne ou >= 2 votes ; la citation doit se retrouver mot pour mot dans la transcription.
"""
import json, re, sys
from pathlib import Path
from rapidfuzz import fuzz
from fusionner import norm, fusionner, DOSSIER

sys.stdout.reconfigure(encoding="utf-8")
RACINE = DOSSIER.parent
DECALAGE = 70


def citation_ok(ep: str, cit: str, cache={}) -> bool:
    if ep not in cache:
        tr = json.load(open(RACINE / f"data/transcripts/{ep}.json", encoding="utf-8"))["segments"]
        cache[ep] = norm(" ".join(s["text"] for s in tr))
    n = norm(cit)
    return bool(n) and len(cit.split()) <= 25 and n in cache[ep]


def main():
    eps_meta = {x["id"]: x for x in json.load(open(RACINE / "data/episodes.json", encoding="utf-8"))}
    recs, deform, relire, sujets = [], [], [], []
    ids = sorted(f.stem for f in (DOSSIER / "data/extractions").glob("*_oeuvres.json") for f in [Path(f.name[:4])])
    for ep in sorted({f.name[:4] for f in (DOSSIER / "data/extractions").glob("*_oeuvres.json")}):
        m = eps_meta[ep]
        for e in fusionner(ep)["entrees"]:
            ligne = f"| {ep} | {e['t']} | {e['intervenant']} | {e['titre']} | {e['createur'] or ''} | {e['avis']} | {e['confiance']} | {e['votes']} | {e.get('doute') or ''} |"
            if e["type"] == "sujet":
                sujets.append(ligne); continue
            ent, cor = norm(e["titre_entendu"]), norm(e["titre"])
            if cor and fuzz.partial_ratio(ent, cor) < 90:
                deform.append(f"| {ep} | {e['t']} | {e['titre_entendu']} | {e['titre']} | {e['createur'] or ''} | {e['confiance']} |")
            if e["intervenant"] == "inconnu" or (e["confiance"] == "basse" and e["votes"] < 2):
                relire.append(ligne); continue
            cit = e["citation"] if citation_ok(ep, e["citation"]) else ""
            recs.append({"episode": ep, "episode_titre": m["titre"], "guid": m["guid"], "date": m["date"],
                         "recommandeur": e["intervenant"], "avis": e["avis"], "kind": e["kind"] if e["kind"] != "sujet" else "autre",
                         "titre_fr": e["titre"], "titre_original": e.get("titre_original"), "createur": e.get("createur"),
                         "annee": e.get("annee"), "resume": e["resume"], "citation": cit,
                         "t_titre": e["t"], "t_affiche": e["t"] + DECALAGE, "votes": e["votes"], "confiance": e["confiance"]})
    (DOSSIER / "data/final.json").write_text(json.dumps({"recommandations": recs}, ensure_ascii=False, indent=1), encoding="utf-8")
    ent = "| Épisode | t (s) | Entendu (Whisper) | Corrigé (Haiku) | Créateur | Confiance |\n|---|---|---|---|---|---|\n"
    (DOSSIER / "deformations.md").write_text(f"# Titres déformés par la transcription ({len(deform)})\n\n{ent}" + "\n".join(deform) + "\n", encoding="utf-8")
    ent2 = "| Épisode | t | Qui | Titre | Créateur | Avis | Confiance | Votes | Doute |\n|---|---|---|---|---|---|---|---|---|\n"
    (DOSSIER / "a_relire.md").write_text(f"# Écartés du site ({len(relire)} œuvres douteuses)\n\n{ent2}" + "\n".join(relire) +
                                          f"\n\n# Sujets sans œuvre ({len(sujets)}) — non affichés sur le site\n\n{ent2}" + "\n".join(sujets) + "\n", encoding="utf-8")
    sans_cit = sum(1 for r in recs if not r["citation"])
    print(f"{len(recs)} recommandations publiables ({sum(r['avis']=='negatif' for r in recs)} négatives, {sans_cit} sans citation vérifiée) ; "
          f"{len(deform)} déformations ; {len(relire)} à relire ; {len(sujets)} sujets.")


if __name__ == "__main__":
    main()
