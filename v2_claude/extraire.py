"""Extraction des recommandations par Claude Haiku (fork v2, à côté de data/).

Sans --run : affiche seulement le plan (appels, tokens estimés, coût estimé). Aucun appel API.
Lit data/transcripts et data/segments en lecture seule ; écrit dans v2_claude/data/.
Reprenable : une passe déjà faite pour un épisode est sautée (--force pour refaire).
"""
import argparse, json, os, sys, time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from env import charger_env  # noqa: E402
from schema import Resultat  # noqa: E402

MODELE = "claude-haiku-5-5"
PRIX_ENTREE, PRIX_SORTIE = 0.10, 0.50          # dollars par million de tokens
USD_EUR = 0.93
PLAFOND_EUR = 1.0                              # arrêt avant le budget de 3 € du user
SORTIE_ESTIMEE = 2500                          # tokens de sortie moyens par appel (hypothèse)
DOSSIER = Path(__file__).resolve().parent
PRO = DOSSIER / "prompts"
PASSES = {
    "oeuvres": "passe_oeuvres.md",
    "negatifs": "passe_negatifs.md",
    "sujets": "passe_sujets.md",
    "unique": None,   # base de comparaison : une seule passe qui fait tout
}
PILOTES = ["0048", "0050", "0090", "0092", "0122", "0124", "0134"]  # remplacé par --episodes


def texte_episode(ep: str) -> str:
    """Transcription avec étiquette de voix (segments ECAPA) et instant en secondes."""
    tr = json.load(open(RACINE / f"data/transcripts/{ep}.json", encoding="utf-8"))["segments"]
    sg = json.load(open(RACINE / f"data/segments/{ep}.json", encoding="utf-8"))
    lignes = []
    for s in tr:
        m = (s["start"] + s["end"]) / 2
        qui = "?"
        for g in sg:
            if g["t_start"] <= m < g["t_end"]:
                qui = {"autre": "?"}.get(g["speaker"], g["speaker"])
                break
        lignes.append(f"[{int(s['start'])}] ({qui}) {s['text'].strip()}")
    return "\n".join(lignes)


def prompt_systeme(passe: str) -> str:
    commun = (PRO / "commun.md").read_text(encoding="utf-8")
    if passe == "unique":
        taches = "\n\n".join((PRO / f).read_text(encoding="utf-8") for k, f in PASSES.items() if f)
        taches = ("## Ta tâche : tout relever en une seule fois\nFais les trois tâches ci-dessous "
                  "(recommandations, avis négatifs, sujets), dans une seule liste.\n\n" + taches)
    else:
        taches = (PRO / PASSES[passe]).read_text(encoding="utf-8")
    return commun + "\n\n" + taches


def estimer_tokens(txt: str) -> int:
    return int(len(txt) / 3.2 * 1.3)   # français + nouveau tokenizer (~30 % de plus) : estimation prudente


def cout_eur(t_in: int, t_out: int) -> float:
    return (t_in * PRIX_ENTREE + t_out * PRIX_SORTIE) / 1e6 * USD_EUR


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--episodes", nargs="+", help="numéros 4 chiffres (ex. 0048 0050)")
    ap.add_argument("--passes", nargs="+", default=list(PASSES), choices=list(PASSES))
    ap.add_argument("--run", action="store_true", help="appelle vraiment l'API (sinon : plan seulement)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    eps = a.episodes or PILOTES
    (DOSSIER / "data/extractions").mkdir(parents=True, exist_ok=True)
    cfile = DOSSIER / "data/couts.json"
    couts = json.load(open(cfile)) if cfile.exists() else {"total_eur": 0.0, "appels": []}

    taches, tot_in = [], 0
    for ep in eps:
        txt = texte_episode(ep)
        for p in a.passes:
            sortie = DOSSIER / f"data/extractions/{ep}_{p}.json"
            if sortie.exists() and not a.force:
                continue
            t_in = estimer_tokens(txt + prompt_systeme(p))
            taches.append((ep, p, txt, t_in, sortie))
            tot_in += t_in
    est = cout_eur(tot_in, SORTIE_ESTIMEE * len(taches))
    print(f"Modèle {MODELE} | épisodes : {', '.join(eps)} | passes : {', '.join(a.passes)}")
    print(f"Appels à faire : {len(taches)} | tokens d'entrée estimés : {tot_in} | sortie estimée : {SORTIE_ESTIMEE * len(taches)}")
    print(f"Coût estimé : {est:.3f} € (plafond de sécurité {PLAFOND_EUR} €, budget user 3 €) | déjà dépensé : {couts['total_eur']:.3f} €")
    if not a.run:
        print("Plan seulement. Ajouter --run pour lancer les appels.")
        return
    charger_env(RACINE / ".env")
    import anthropic
    client = anthropic.Anthropic()
    for ep, p, txt, t_in, sortie in taches:
        if couts["total_eur"] >= PLAFOND_EUR:
            print(f"Plafond de {PLAFOND_EUR} € atteint : arrêt."); break
        t0 = time.time()
        r = client.messages.parse(
            model=MODELE, max_tokens=12000,
            system=prompt_systeme(p),
            messages=[{"role": "user", "content": f"Épisode {ep}. Transcription :\n\n{txt}"}],
            output_format=Resultat,
        )
        if r.stop_reason == "refusal" or r.parsed_output is None:
            print(f"  {ep} {p} : pas de résultat exploitable (stop_reason={r.stop_reason})"); continue
        u = r.usage
        c = cout_eur(u.input_tokens, u.output_tokens)
        couts["total_eur"] += c
        couts["appels"].append({"ep": ep, "passe": p, "in": u.input_tokens, "out": u.output_tokens, "eur": round(c, 5)})
        tmp = sortie.with_suffix(".tmp")
        tmp.write_text(json.dumps({"episode": ep, "passe": p, "modele": MODELE,
                                   "usage": {"in": u.input_tokens, "out": u.output_tokens},
                                   "entrees": [e.model_dump() for e in r.parsed_output.entrees]},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, sortie)
        cfile.write_text(json.dumps(couts, indent=1), encoding="utf-8")
        print(f"  {ep} {p} : {len(r.parsed_output.entrees)} entrées, {u.input_tokens}+{u.output_tokens} tokens, "
              f"{c:.4f} €, {time.time()-t0:.0f}s")
    print(f"Total dépensé : {couts['total_eur']:.3f} €")


if __name__ == "__main__":
    main()
