"""Site v2 (Haiku) : réutilise le générateur du site principal, qui suit les maquettes, vers v2_claude/site/.
Usage : python v2_claude/build_site.py   puis   python -m http.server 8011 -d v2_claude/site
"""
import json, sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import os
os.chdir(RACINE)
import build_site as b

b.OUT = RACINE / "v2_claude" / "site"
b.TYPES.update({"emission": "Émission"})
b.PLURIEL.update({"emission": "émissions"})


def charger_v2():
    d = json.loads((RACINE / "v2_claude/data/final.json").read_text(encoding="utf-8"))
    eps = {x["id"]: x for x in json.loads((RACINE / "data/episodes.json").read_text(encoding="utf-8"))}
    return [r for r in d["recommandations"] if r["recommandeur"] in b.COUL], eps, d


b.charger = charger_v2
b.main()
