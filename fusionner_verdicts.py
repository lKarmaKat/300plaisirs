"""Fusionne les verdicts des agents (data/pretraitement/agent/lot_*.json) en un seul fichier indexé par id de cas.
Contrôle la validité (clés, valeurs, doublons). Sortie : data/pretraitement/verdicts_agent.json. Idempotent."""
import json, sys
from pathlib import Path
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
DOSSIER = Path("data/pretraitement")
CLES = {"id", "action", "titre", "titre_original", "createur", "annee", "annee_source", "candidat", "avis", "kind", "raison", "confiance"}
ACTIONS, AVIS, CONF = {"garder", "corriger", "supprimer"}, {"positif", "mitige", "negatif"}, {"haute", "moyenne", "basse"}

tout, problemes = {}, []
for f in sorted((DOSSIER / "agent").glob("lot_*.json")):
    try:
        lot = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        problemes.append(f"{f.name} : JSON invalide ({e})")
        continue
    for v in lot:
        if CLES - set(v) or v["action"] not in ACTIONS or v["avis"] not in AVIS or v["confiance"] not in CONF:
            problemes.append(f"{f.name} : verdict invalide pour {v.get('id')}")
            continue
        if v["id"] in tout:
            problemes.append(f"{f.name} : doublon {v['id']}")
        tout[v["id"]] = v
ecrire_json(DOSSIER / "verdicts_agent.json", tout, indent=1)
from collections import Counter
print(len(tout), "verdicts ;", dict(Counter(v["confiance"] for v in tout.values())), dict(Counter(v["action"] for v in tout.values())))
for p in problemes:
    print("PROBLÈME :", p)
