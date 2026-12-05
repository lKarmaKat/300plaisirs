"""Génère les maquettes sombres (*-sombre.dc.html) à partir des maquettes claires, avec theme.py (même palette que le site).
À relancer après toute modification d'une maquette claire. Les maquettes claires restent la source de vérité.
Usage : python maquettes/generer_sombre.py
"""
import json, re, sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent))
import theme

PAGES = ["Main", "Episodes", "Episode", "Personne"]   # écrans publics ; l'outil de relecture (privé) n'a pas de thème sombre

for nom in PAGES:
    s = (ICI / f"{nom}.dc.html").read_text(encoding="utf-8")
    s = theme.variabiliser(s)
    # liens entre maquettes : vers les versions sombres
    s = re.sub(r'href="(Main|Episodes|Episode|Personne)\.dc\.html"', r'href="\1-sombre.dc.html"', s)
    s = s.replace("</nav>\n  </header>", theme.variabiliser(theme.BOUTON.format(texte="☀ Clair")) + "</nav>\n  </header>", 1)
    s = s.replace('<nav style="display:flex;flex-wrap:wrap;gap:28px;', '<nav style="display:flex;flex-wrap:wrap;align-items:center;gap:28px;', 1)
    s = s.replace("<style>", "<style>" + theme.css("sombre"), 1)
    s = re.sub(r"<title>(.*?)</title>", r"<title>\1 (sombre)</title>", s, count=1)
    (ICI / f"{nom}-sombre.dc.html").write_text(s, encoding="utf-8")
    print("écrit", f"{nom}-sombre.dc.html")

# tableau blanc : une rangée « sombre » sous la rangée claire
c = json.loads((ICI / "canvas.json").read_text(encoding="utf-8"))
titres = {"Main": "1 · Accueil", "Episodes": "2 · Liste des épisodes", "Episode": "3 · Page d'un épisode", "Personne": "4 · Page d'une personne"}
for nom in PAGES:
    b = dict(c["boards"][f"{nom}.dc.html"])
    b["y"] = 1700
    b["title"] = titres[nom] + " (thème sombre)"
    c["boards"][f"{nom}-sombre.dc.html"] = b
c["order"] = [k for k in c["order"] if "sombre" not in k] + [f"{n}-sombre.dc.html" for n in PAGES]
(ICI / "canvas.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
