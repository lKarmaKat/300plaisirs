"""Étape 7 — Pré-traitement des cas de relecture avec le LLM local (Ollama).

Pour chaque cas de l'outil de relecture, le modèle relit la transcription 60 s avant / 90 s après le titre
(avec qui parle), les candidats des bases (TMDB, MusicBrainz, Open Library...) et les années déjà repérées,
puis propose un verdict : garder / corriger / supprimer, avec titre, artiste, année, avis et confiance.
Des contrôles par le code (pas par le LLM) vérifient que l'artiste et l'année annoncés sont bien dans le texte.

SANS --run : affiche seulement le plan (nombre d'appels, tokens estimés). Aucun appel au LLM.
Usage :
  python pretraiter.py                      # plan sur tous les cas
  python pretraiter.py --echantillon 20     # 20 cas dont ceux déjà tranchés à la main
  python pretraiter.py --run [--echantillon N] [--force]
Sortie : data/pretraitement/verdicts.json  {id_cas: verdict}  (reprenable, écriture atomique).
Les décisions humaines (data/relecture/decisions.json) passent toujours avant.
"""
import argparse, json, re, sys, time
from pathlib import Path
from typing import Literal, Optional

import requests, yaml
from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from relecture import charger_cas, lire_decisions
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
EX = cfg["extract"]
DATA = Path(cfg["ingest"]["data_dir"])
SORTIE = DATA / "pretraitement" / "verdicts.json"


class Avis(BaseModel):
    est_reco: bool = Field(description="vrai si l'intervenant recommande, critique ou donne VRAIMENT son avis sur cette œuvre/ce produit")
    avis: Literal["positif", "mitige", "negatif"]
    raison: str = Field(max_length=200)


class Choix(BaseModel):
    candidat: int = Field(description="numéro du candidat qui est LA bonne œuvre, -1 si aucun ne correspond")
    raison: str = Field(max_length=200)


CONTEXTE = """Tu relis un extrait du podcast « 300% Plaisir » : trois amis (Etienne, Camille, Clément alias Babor) présentent chacun leurs
coups de cœur culturels, et parfois leurs flops. La transcription est automatique : les noms propres sont souvent mal écrits."""

SYSTEME_AVIS = CONTEXTE + """
Question : à propos de l'œuvre indiquée, que pense VRAIMENT l'intervenant qui en parle ?
- est_reco = faux si c'est une publicité, une blague, un mot ordinaire, ou une œuvre seulement nommée/diffusée sans avis de l'intervenant.
- avis = positif s'il aime, la présente avec enthousiasme ou la conseille ; negatif s'il n'aime pas ou déconseille ; mitige s'il est partagé.
- Juge le sens de TOUTE la présentation, pas un mot isolé. Une phrase neutre (« je peux simplement vous le faire écouter ») n'est pas négative :
  quand un intervenant choisit de présenter un morceau ou une œuvre dans son passage de coups de cœur, l'avis est positif sauf critique claire."""

SYSTEME_CHOIX = CONTEXTE + """
Question : parmi les candidats des bases de données, lequel est EXACTEMENT l'œuvre dont parle l'intervenant ?
- Compare titre, artiste/auteur/réalisateur, année, type avec ce qui est dit dans l'extrait.
- Réponds -1 si aucun candidat ne correspond clairement (autre langue, autre œuvre homonyme, titre différent). Ne choisis jamais par défaut.
- Si l'extrait donne l'artiste, le candidat doit être de cet artiste."""

N_VOTES = 3


def contexte(cas: dict) -> str:
    ep, t = cas["episode"], cas["t"] or 0
    tr = json.loads((DATA / "transcripts" / f"{ep}.json").read_text(encoding="utf-8"))
    segs = json.loads((DATA / "segments" / f"{ep}.json").read_text(encoding="utf-8"))
    def qui(x):
        return next((s["speaker"] for s in segs if s["t_start"] <= x < s["t_end"]), "?")
    lignes = [f"[{int(s['start'])//60}:{int(s['start'])%60:02d}] ({qui(s['start'])}) {s['text'].strip()}"
              for s in tr["segments"] if t - 60 <= s["start"] <= t + 90]
    return "\n".join(lignes)


def en_tete(cas: dict) -> str:
    annees = "; ".join(a["annee"] for a in cas.get("annees_texte", [])) or "aucune repérée"
    t = int(cas["t"])
    return (f"- Œuvre entendue : « {cas['brut']} » (type : {cas['kind']})\n- Recommandeur supposé : {cas.get('qui') or '?'} ; titre dit à {t//60}:{t%60:02d}\n"
            f"- Artiste/auteur détecté : {cas.get('createur') or 'aucun'}\n- Années repérées dans le texte : {annees}\n")


def prompt_avis(cas: dict) -> str:
    return f"{SYSTEME_AVIS}\n\n{en_tete(cas)}\nEXTRAIT\n{contexte(cas)}\n"


def prompt_choix(cas: dict) -> str:
    cands = "\n".join(f"{i}. {s['titre']} ({s.get('annee') or '?'}) — {s.get('extra') or ''} [{s['source']}]" for i, s in enumerate(cas["suggestions"]))
    return f"{SYSTEME_CHOIX}\n\n{en_tete(cas)}\nCANDIDATS\n{cands}\n\nEXTRAIT\n{contexte(cas)}\n"


def _present(valeur: str, texte: str) -> bool:
    """Le nom apparaît-il (même approximativement) dans le texte ?"""
    v = re.sub(r"[^\w ]", " ", valeur.lower()).strip()
    t = re.sub(r"[^\w ]", " ", texte.lower())
    return bool(v) and (v in t or fuzz.partial_ratio(v, t) >= 88)


def appeler(prompt: str, schema, temperature: float):
    r = requests.post(f"{EX['ollama_url']}/api/chat", timeout=EX["timeout_s"], json={
        "model": EX["modele"], "stream": False, "think": False, "format": schema.model_json_schema(),
        "options": {"num_ctx": EX["num_ctx"], "num_predict": 300, "temperature": temperature},
        "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return schema.model_validate_json(r.json()["message"]["content"])


def majorite(valeurs: list):
    """(valeur majoritaire, part des votes qui sont d'accord)."""
    v = max(set(valeurs), key=valeurs.count)
    return v, valeurs.count(v) / len(valeurs)


def juger(cas: dict) -> dict:
    """Verdict = votes répétés sur des questions étroites + contrôles par le code."""
    alertes = []
    votes = [appeler(prompt_avis(cas), Avis, 0.1 if i == 0 else 0.6) for i in range(N_VOTES)]
    est_reco, p_reco = majorite([v.est_reco for v in votes])
    avis, p_avis = majorite([v.avis for v in votes])
    raison = next((v.raison for v in votes if v.est_reco == est_reco and v.avis == avis), votes[0].raison)
    candidat, p_cand, titre, annee = -1, 1.0, cas["brut"], None
    if est_reco and cas["suggestions"]:
        choix = [appeler(prompt_choix(cas), Choix, 0.1 if i == 0 else 0.6) for i in range(N_VOTES)]
        candidat, p_cand = majorite([c.candidat for c in choix if -1 <= c.candidat < len(cas["suggestions"])] or [-1])
        if candidat >= 0:
            titre, annee = cas["suggestions"][candidat]["titre"], cas["suggestions"][candidat].get("annee") or None
    createur = cas.get("createur") or None
    if createur and not _present(createur, contexte(cas)):
        alertes.append(f"artiste « {createur} » absent de l'extrait")
    if cas.get("avis") and cas["avis"] != avis:
        alertes.append(f"avis différent de l'extraction ({cas['avis']} → {avis})")
    confiance = round(min(p_reco, p_avis, p_cand), 2)
    action = "supprimer" if not est_reco else ("corriger" if (candidat >= 0 or avis != (cas.get("avis") or "positif")) else "garder")
    return {"est_reco": est_reco, "action": action, "titre": titre, "createur": createur, "annee": annee,
            "annee_source": "base" if annee else "absente", "candidat": candidat, "avis": avis, "raison": raison,
            "confiance": confiance, "votes": {"reco": p_reco, "avis": p_avis, "candidat": p_cand}, "alertes": alertes,
            "auto": confiance >= 0.99 and not alertes and (est_reco or p_reco >= 0.99)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--run", action="store_true", help="lance réellement le LLM")
    ap.add_argument("--echantillon", type=int, default=0, help="N cas (dont ceux déjà tranchés à la main)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    cas = [c for c in charger_cas() if c["type"] == "reco"]
    dec = lire_decisions()
    if a.echantillon:
        tranches = [c for c in cas if c["id"] in dec]
        autres = [c for c in cas if c["id"] not in dec and "Sans source" not in c["motifs"][:1]]
        pas = max(1, len(autres) // max(1, a.echantillon - len(tranches)))
        cas = tranches + autres[::pas][: a.echantillon - len(tranches)]
    verdicts = json.loads(SORTIE.read_text(encoding="utf-8")) if SORTIE.exists() else {}
    a_faire = [c for c in cas if a.force or c["id"] not in verdicts]
    tok = sum(len(prompt_avis(c)) * N_VOTES + (len(prompt_choix(c)) * N_VOTES if c['suggestions'] else 0) for c in a_faire) // 3.5
    print(f"{len(cas)} cas ciblés, {len(a_faire)} à traiter (déjà faits : {len(cas) - len(a_faire)}) ; ≈ {int(tok):,} tokens d'entrée.")
    if not a.run:
        print("Plan seulement : ajoute --run pour lancer le LLM.")
        return
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(a_faire, 1):
        t0 = time.time()
        try:
            v = juger(c)
        except Exception as e:
            print(f"  [{i}/{len(a_faire)}] {c['id']} ERREUR : {e}")
            continue
        v["secondes"] = round(time.time() - t0, 1)
        verdicts[c["id"]] = v
        ecrire_json(SORTIE, verdicts, indent=1)
        print(f"  [{i}/{len(a_faire)}] {c['episode']} {c['brut'][:28]:28} -> {v['action']:9} {v['titre'][:30]:30} "
              f"| {v['createur'] or '-'} | {v['annee'] or '-'} | {v['avis']} | cand {v['candidat']} | conf {v['confiance']:.2f}"
              f"{' AUTO' if v['auto'] else ''} {'⚠ ' + '; '.join(v['alertes']) if v['alertes'] else ''}")


if __name__ == "__main__":
    main()
