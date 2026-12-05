"""Thème clair/sombre partagé : site principal, site v2 et maquettes sombres (une seule source de vérité).

Les maquettes clair utilisent des couleurs en dur. `appliquer()` remplace chacune par une variable CSS
(--ink, --bg…) puis ajoute les palettes clair/sombre. Le jaune devient un ocre sombre en thème sombre (texte clair dessus).
"""
import re

CLAIR = {"ink": "#14131A", "bg": "#FFFFFF", "muted": "#3B3A45", "line": "#E4E2EA", "line2": "#C9C7D1",
         "soft": "#F2F0F6", "c1": "#2447D6", "c2": "#B3125B", "c3": "#0B7A5B", "jaune": "#FFD23F"}
# sombre : couleurs des intervenants désaturées, jaune remplacé par un ocre sombre (texte clair lisible dessus)
SOMBRE = {"ink": "#E6E4EC", "bg": "#14131A", "muted": "#A9A7B5", "line": "#34323F", "line2": "#4A4857",
          "soft": "#24222D", "c1": "#8A9BD6", "c2": "#D98BAF", "c3": "#6FB89A", "jaune": "#6A5718"}
# couleur d'origine (maquettes) -> variable
VERS_VAR = {v.upper(): k for k, v in CLAIR.items()}
VERS_VAR["#FFF"] = "bg"


def _bloc(p: dict) -> str:
    return ";".join(f"--{k}:{v}" for k, v in p.items())


def css(defaut: str = "clair") -> str:
    """Feuille de style des deux thèmes. `defaut` = thème de :root (le site bascule avec data-theme)."""
    base, autre = (CLAIR, SOMBRE) if defaut == "clair" else (SOMBRE, CLAIR)
    return (f":root{{{_bloc(base)};color-scheme:{'light' if defaut == 'clair' else 'dark'}}}"
            f"[data-theme={'dark' if defaut == 'clair' else 'light'}]{{{_bloc(autre)};color-scheme:{'dark' if defaut == 'clair' else 'light'}}}"
)


def variabiliser(html: str) -> str:
    """Remplace les couleurs d'origine par des variables (hors jaune)."""
    return re.sub(r"#(?:14131A|FFFFFF|3B3A45|E4E2EA|C9C7D1|F2F0F6|2447D6|B3125B|0B7A5B|FFD23F|FFF)\b",
                  lambda m: f"var(--{VERS_VAR[m.group(0).upper()]})", html, flags=re.I)


BOUTON = ('<button type="button" id="theme" aria-label="Changer de thème clair ou sombre" '
          'style="font:inherit;font-weight:600;font-size:15px;padding:8px 14px;min-height:44px;border:2px solid #14131A;'
          'background:#FFFFFF;color:#14131A;cursor:pointer">{texte}</button>')

SCRIPT_TETE = ("<script>try{var t=localStorage.getItem('theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');"
               "document.documentElement.dataset.theme=t}catch(e){}</script>")
SCRIPT_BOUTON = ("<script>(function(){var b=document.getElementById('theme');if(!b)return;"
                 "function maj(){b.textContent=document.documentElement.dataset.theme==='dark'?'☀ Clair':'☾ Sombre'}"
                 "b.onclick=function(){var n=document.documentElement.dataset.theme==='dark'?'light':'dark';"
                 "document.documentElement.dataset.theme=n;try{localStorage.setItem('theme',n)}catch(e){}maj()};maj()})();</script>")
