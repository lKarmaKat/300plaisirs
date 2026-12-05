"""Étape 9 — Génère le site statique (lecture seule) dans site/ à partir de data/final/recommandations.json.

Pages : index.html (recommandations, filtres), episodes.html, episode/<id>.html, personne/<slug>.html, a-propos.html.
Aucune transcription : seulement titres, résumés et citations de 25 mots maximum. Aucun appel réseau (polices système).
Les liens « Écouter » ouvrent la page de l'épisode sur Acast (pas de lien direct vers le mp3).
Usage : python build_site.py   puis ouvrir site/index.html (ou : python -m http.server -d site 8000).
"""
import html, json, re, shutil, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
SRC = Path("data/final/recommandations.json")
OUT = Path("site")
PERSONNES = {"Etienne": ("etienne", "#2447D6"), "Camille": ("camille", "#B3125B"), "Clément": ("clement", "#0B7A5B")}
TYPES = {"film": "Film", "serie": "Série", "musique": "Musique", "livre": "Livre", "bd": "BD", "jeu_video": "Jeu vidéo",
         "podcast": "Podcast", "spectacle": "Spectacle", "produit": "Produit", "autre": "Autre"}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
TIP = "Écouter l'extrait sur Acast (le timestamp est approximatif : vous pouvez avoir à reculer d'1 minute pour trouver l'extrait)"
e = html.escape


def date_fr(d: str) -> str:
    a, m, j = d.split("-")
    return f"{int(j)} {MOIS[int(m) - 1]} {a}"


def mmss(s: float) -> str:
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


def nom_episode(t: str) -> str:
    return re.sub(r"^300% ", "", t or "")


def couleur(qui):
    return PERSONNES.get(qui, ("", "#14131A"))[1]


CSS = """
:root{--ink:#14131A;--gris:#3B3A45;--ligne:#C9C7D1;--fond:#F6F5F9;--jaune:#FFD23F}
*{box-sizing:border-box}
body{margin:0;font-family:Inter,'Segoe UI',system-ui,sans-serif;color:var(--ink);background:#fff;line-height:1.5}
a{color:var(--ink)}a:hover{color:#2447D6}
:focus-visible{outline:3px solid #2447D6;outline-offset:2px}
header{display:flex;flex-wrap:wrap;gap:16px;align-items:center;justify-content:space-between;padding:18px 40px;border-bottom:2px solid var(--ink)}
.logo{display:flex;align-items:center;gap:12px;font-weight:800;font-size:22px;text-decoration:none}
.logo b{background:var(--jaune);padding:3px 10px;border:2px solid var(--ink)}
nav{display:flex;flex-wrap:wrap;gap:24px;font-weight:500}
nav a{text-decoration:none;min-height:44px;display:inline-flex;align-items:center}
nav a[aria-current=page]{font-weight:700;text-decoration:underline}
main{padding:32px 40px;max-width:1240px;margin:0 auto}
h1{font-size:44px;line-height:1.1;margin:0 0 12px}h2{font-size:24px;margin:32px 0 12px}
.chapo{font-size:18px;color:var(--gris);max-width:760px}
.filtres{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;margin:20px 0}
.groupe{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.groupe>span{font-weight:700;font-size:14px;margin-right:4px}
.puce{font:inherit;font-weight:600;font-size:14px;min-height:44px;padding:0 14px;border:2px solid var(--c,var(--ink));color:var(--c,var(--ink));background:#fff;cursor:pointer}
.puce[aria-pressed=true]{background:var(--c,var(--ink));color:#fff}
input[type=search],select{font:inherit;min-height:44px;padding:0 10px;border:2px solid var(--ink);background:#fff}
.liste{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}
.carte{border:2px solid var(--ink);border-left:10px solid var(--c);padding:16px 18px;display:flex;flex-direction:column;gap:6px;background:#fff}
.carte .haut{display:flex;justify-content:space-between;gap:8px;font-size:13px;color:var(--gris)}
.type{font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;background:var(--jaune);padding:2px 8px}
.carte h3{margin:0;font-size:21px;line-height:1.2}
.meta{font-size:14px;color:var(--gris)}
.citation{margin:0;padding-left:12px;border-left:3px solid var(--ligne);color:var(--gris);font-size:15px}
.qui{font-weight:700}
.ecouter{align-self:flex-start;margin-top:4px;display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 14px;font-weight:700;background:var(--ink);color:#fff;text-decoration:none;border:2px solid var(--ink)}
.ecouter:hover{background:#fff;color:var(--ink)}
.flop{border-color:#B3125B}.tag-flop{background:#B3125B;color:#fff;padding:2px 8px;font-size:12px;font-weight:700}
.ep{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;justify-content:space-between;border:2px solid var(--ink);padding:14px 18px;text-decoration:none;margin-bottom:12px}
.ep:hover{background:var(--fond)}
.barre{display:flex;align-items:center;gap:12px;margin:6px 0}.barre i{display:block;height:20px;background:var(--c)}
.palmares{background:var(--jaune);border:2px solid var(--ink);padding:20px;margin-top:24px}
.palmares .carte{margin-bottom:12px}
footer{border-top:2px solid var(--ink);padding:24px 40px;font-size:13px;color:var(--gris);display:flex;flex-wrap:wrap;gap:8px 32px}
.vide{padding:24px;border:2px dashed var(--ligne)}
@media(max-width:640px){main,header,footer{padding-left:16px;padding-right:16px}h1{font-size:32px}}
"""

JS_INDEX = """
const D=__DATA__, P=__PERS__, T=__TYPES__, TIP=__TIP__;
const etat={qui:new Set(),type:new Set(),flops:false,q:'',tri:'recent',n:30};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function carte(r){const c=(P[r.qui]||['','#14131A'])[1];
 return `<article class="carte ${r.avis==='negatif'?'flop':''}" style="--c:${c}"><div class="haut"><span class="type">${esc(T[r.kind]||r.kind)}</span><a href="episode/${esc(r.ep)}.html">${esc(r.ept)}</a></div>
 <h3>${esc(r.titre)}</h3>${r.orig&&r.orig!==r.titre?`<div class="meta">Titre original : ${esc(r.orig)}</div>`:''}
 <div class="meta"><span class="qui" style="color:${c}">${esc(r.qui)}</span>${r.createur?' · '+esc(r.createur):''}${r.annee?' · '+esc(r.annee):''} ${r.avis==='negatif'?'<span class="tag-flop">FLOP</span>':''}</div>
 ${r.cit?`<p class="citation">« ${esc(r.cit)} »</p>`:''}
 <a class="ecouter" href="${esc(r.url)}" target="_blank" rel="noopener" title="${esc(TIP)}" aria-label="${esc(TIP)}">▶ ${esc(r.t)}</a></article>`}
function rendre(){let l=D.filter(r=>(!etat.qui.size||etat.qui.has(r.qui))&&(!etat.type.size||etat.type.has(r.kind))&&(!etat.flops||r.avis==='negatif')&&
  (!etat.q||(r.titre+' '+(r.orig||'')+' '+(r.createur||'')).toLowerCase().includes(etat.q)));
 l.sort(etat.tri==='titre'?(a,b)=>a.titre.localeCompare(b.titre,'fr'):etat.tri==='qui'?(a,b)=>a.qui.localeCompare(b.qui,'fr')||b.date.localeCompare(a.date):(a,b)=>b.date.localeCompare(a.date)||a.ep.localeCompare(b.ep));
 document.getElementById('nb').textContent=l.length+' recommandation'+(l.length>1?'s':'');
 document.getElementById('liste').innerHTML=l.length?l.slice(0,etat.n).map(carte).join(''):'<div class="vide">Aucune recommandation ne correspond à ces filtres.</div>';
 document.getElementById('plus').hidden=l.length<=etat.n;}
function puces(id,items,set,col){const el=document.getElementById(id);
 el.innerHTML=items.map(([k,l,c])=>`<button class="puce" type="button" aria-pressed="false" data-k="${esc(k)}" style="${c?'--c:'+c:''}">${esc(l)}</button>`).join('');
 el.querySelectorAll('button').forEach(b=>b.onclick=()=>{const k=b.dataset.k;set.has(k)?set.delete(k):set.add(k);b.setAttribute('aria-pressed',set.has(k));etat.n=30;rendre()})}
puces('f-qui',Object.entries(P).map(([n,v])=>[n,n,v[1]]),etat.qui);
const types=[...new Set(D.map(r=>r.kind))];puces('f-type',types.map(k=>[k,T[k]||k]),etat.type);
document.getElementById('f-flops').onclick=e=>{etat.flops=!etat.flops;e.target.setAttribute('aria-pressed',etat.flops);rendre()};
document.getElementById('q').oninput=e=>{etat.q=e.target.value.trim().toLowerCase();etat.n=30;rendre()};
document.getElementById('tri').onchange=e=>{etat.tri=e.target.value;rendre()};
document.getElementById('plus').onclick=()=>{etat.n+=30;rendre()};
rendre();
"""


def page(titre: str, corps: str, actif: str, prefixe: str = "") -> str:
    def lien(href, nom, cle):
        return f'<a href="{prefixe}{href}"{" aria-current=page" if actif == cle else ""}>{nom}</a>'
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(titre)} — 300% Plaisir · l'index</title><style>{CSS}</style></head><body>
<header><a class="logo" href="{prefixe}index.html"><b>300%</b> Plaisir · l'index</a>
<nav>{lien('index.html', 'Recommandations', 'reco')}{lien('episodes.html', 'Épisodes', 'ep')}{lien('personne/camille.html', 'Les trois', 'pers')}{lien('a-propos.html', 'À propos', 'apropos')}</nav></header>
<main>{corps}</main>
<footer><span>Résumés écrits par nos soins. Citations de 25 mots maximum. Aucune transcription n'est publiée.</span>
<span>Site non officiel et sans lien avec les créateurs du podcast. Les épisodes s'écoutent sur Acast.</span></footer></body></html>"""


def carte_html(r: dict, prefixe: str = "") -> str:
    c = couleur(r["recommandeur"])
    meta = " · ".join(str(x) for x in (r.get("createur"), r.get("annee")) if x)
    orig = f'<div class="meta">Titre original : {e(r["titre_original"])}</div>' if r.get("titre_original") and r["titre_original"] != r["titre_fr"] else ""
    cit = f'<p class="citation">« {e(r["citation"])} »</p>' if r.get("citation") else ""
    flop = ' <span class="tag-flop">FLOP</span>' if r["avis"] == "negatif" else ""
    return f"""<article class="carte{' flop' if r['avis'] == 'negatif' else ''}" style="--c:{c}"><div class="haut"><span class="type">{e(TYPES.get(r['kind'], r['kind']))}</span>
<a href="{prefixe}episode/{r['episode']}.html">{e(nom_episode(r['episode_titre']))}</a></div><h3>{e(r['titre_fr'])}</h3>{orig}
<div class="meta"><span class="qui" style="color:{c}">{e(r['recommandeur'])}</span>{' · ' + e(meta) if meta else ''}{flop}</div>{cit}
<a class="ecouter" href="{lien_acast(r)}" target="_blank" rel="noopener" title="{e(TIP)}" aria-label="{e(TIP)}">▶ {mmss(r['t_affiche'])}</a></article>"""


def lien_acast(r: dict) -> str:
    return f"https://shows.acast.com/300-plaisir/episodes/{r['guid']}"


def main():
    d = json.loads(SRC.read_text(encoding="utf-8"))
    recs = [r for r in d["recommandations"] if r.get("recommandeur") in PERSONNES]
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "episode").mkdir(parents=True)
    (OUT / "personne").mkdir()

    # ---- accueil
    data = [{"ep": r["episode"], "ept": nom_episode(r["episode_titre"]), "date": r["date"], "titre": r["titre_fr"], "orig": r.get("titre_original"),
             "kind": r["kind"], "qui": r["recommandeur"], "createur": r.get("createur"), "annee": r.get("annee"), "avis": r["avis"],
             "cit": r.get("citation"), "t": mmss(r["t_affiche"]), "url": lien_acast(r)} for r in recs]
    js = (JS_INDEX.replace("__DATA__", json.dumps(data, ensure_ascii=False)).replace("__PERS__", json.dumps({k: v for k, v in PERSONNES.items()}, ensure_ascii=False))
          .replace("__TYPES__", json.dumps(TYPES, ensure_ascii=False)).replace("__TIP__", json.dumps(TIP, ensure_ascii=False)))
    corps = f"""<h1>Ce qui leur a fait plaisir</h1>
<p class="chapo">Les coups de cœur (et quelques flops) d'Etienne, Camille et Clément dans les mini-zodes de 300% Plaisir : films, séries, musiques, livres, spectacles…
Un clic sur l'heure ouvre l'épisode sur Acast.</p>
<div class="filtres"><div class="groupe"><span>Qui ?</span><span id="f-qui" class="groupe"></span></div>
<div class="groupe"><span>Quoi ?</span><span id="f-type" class="groupe"></span></div>
<button class="puce" id="f-flops" type="button" aria-pressed="false" style="--c:#B3125B">Seulement les flops</button></div>
<div class="filtres"><label>Rechercher <input type="search" id="q" placeholder="titre, artiste…"></label>
<label>Trier par <select id="tri"><option value="recent">Plus récents</option><option value="titre">Titre (A-Z)</option><option value="qui">Qui recommande</option></select></label>
<strong id="nb" aria-live="polite"></strong></div>
<div class="liste" id="liste"></div><p><button class="puce" id="plus" type="button">Voir plus</button></p>
<script>{js}</script>"""
    (OUT / "index.html").write_text(page("Recommandations", corps, "reco"), encoding="utf-8")

    # ---- épisodes
    par_ep = defaultdict(list)
    for r in recs:
        par_ep[r["episode"]].append(r)
    eps = sorted(par_ep.items(), key=lambda kv: (kv[1][0]["date"], kv[0]), reverse=True)
    lignes = ""
    for ep, rs in eps:
        pers = Counter(r["recommandeur"] for r in rs)
        pastilles = " ".join(f'<span style="color:{couleur(p)};font-weight:700">{p} ({n})</span>' for p, n in pers.items())
        lignes += f'<a class="ep" href="episode/{ep}.html"><span><strong>{e(nom_episode(rs[0]["episode_titre"]))}</strong><br><span class="meta">{date_fr(rs[0]["date"])}</span></span><span>{len(rs)} recommandation{"s" if len(rs) > 1 else ""} · {pastilles}</span></a>\n'
    (OUT / "episodes.html").write_text(page("Épisodes", f'<h1>Les épisodes</h1><p class="chapo">{len(eps)} mini-zodes déjà dépouillés ; les autres arrivent à mesure de la relecture.</p>{lignes}', "ep"), encoding="utf-8")

    # ---- pages épisode
    for ep, rs in par_ep.items():
        cartes = "\n".join(f'<div>{carte_html(r, "../")}</div>' for r in sorted(rs, key=lambda x: x["t_titre"]))
        corps = (f'<p><a href="../episodes.html">← Tous les épisodes</a></p><div class="meta">Mini-zode · {date_fr(rs[0]["date"])}</div>'
                 f'<h1>{e(nom_episode(rs[0]["episode_titre"]))}</h1>'
                 f'<p><a class="ecouter" href="{lien_acast(rs[0])}" target="_blank" rel="noopener">Écouter l\'épisode sur Acast</a></p>'
                 f'<h2>{len(rs)} recommandation{"s" if len(rs) > 1 else ""}</h2><div class="liste">{cartes}</div>')
        (OUT / "episode" / f"{ep}.html").write_text(page(nom_episode(rs[0]["episode_titre"]), corps, "ep", "../"), encoding="utf-8")

    # ---- pages personne
    for nom, (slug, col) in PERSONNES.items():
        rs = [r for r in recs if r["recommandeur"] == nom]
        types = Counter(r["kind"] for r in rs)
        mx = max(types.values()) if types else 1
        barres = "".join(f'<div class="barre" style="--c:{col}"><span style="flex:0 0 110px">{TYPES.get(k, k)}</span><div style="flex:1"><i style="width:{100 * n // mx}%"></i></div><strong>{n}</strong></div>'
                         for k, n in types.most_common())
        coeurs = "".join(carte_html(r, "../") for r in sorted((r for r in rs if r["avis"] != "negatif"), key=lambda x: x["date"], reverse=True)[:12])
        flops = [r for r in rs if r["avis"] == "negatif"]
        bloc_flops = (f'<section class="palmares"><h2 style="margin-top:0">Le palmarès des flops</h2><p>Ce que {nom} n\'a pas aimé du tout, dans ses propres mots.</p>'
                      + "".join(carte_html(r, "../") for r in flops) + "</section>") if flops else ""
        choix = " ".join(f'<a class="puce" style="--c:{c};text-decoration:none;display:inline-flex;align-items:center" href="{s}.html"{" aria-current=page" if s == slug else ""}>{n}</a>' for n, (s, c) in PERSONNES.items())
        corps = (f'<div class="groupe">{choix}</div><h1 style="color:{col};font-size:64px;margin-top:16px">{nom}</h1>'
                 f'<p class="chapo">{len(rs)} recommandation{"s" if len(rs) > 1 else ""} repérée{"s" if len(rs) > 1 else ""} dans les mini-zodes.</p>'
                 f'<h2>Ce qu\'il ou elle recommande le plus</h2>{barres}<h2>Ses coups de cœur</h2><div class="liste">{coeurs}</div>{bloc_flops}')
        (OUT / "personne" / f"{slug}.html").write_text(page(nom, corps, "pers", "../"), encoding="utf-8")

    # ---- à propos
    apropos = """<h1>À propos</h1><p class="chapo">Cet index recense, épisode par épisode, ce que les trois animateurs de 300% Plaisir recommandent dans leurs mini-zodes (les « bonus »).</p>
<h2>Comment ça marche</h2><p>Les épisodes sont transcrits automatiquement, découpés par voix, puis un programme repère les recommandations. Elles sont ensuite relues et corrigées à la main.
Il peut rester des erreurs : titre mal orthographié, mauvais intervenant, année approximative.</p>
<h2>Les heures affichées</h2><p>L'heure indiquée est approximative. Elle sert de repère sur la page Acast de l'épisode : selon les publicités insérées, il faudra peut-être reculer d'environ une minute.</p>
<h2>Droits</h2><p>Aucune transcription n'est publiée : seulement des titres, des résumés écrits par nos soins et de courtes citations (25 mots maximum). Ce site est un projet personnel, non officiel et non commercial.
Les films et séries sont référencés grâce à TMDB (This product uses the TMDB API but is not endorsed or certified by TMDB).</p>"""
    (OUT / "a-propos.html").write_text(page("À propos", apropos, "apropos"), encoding="utf-8")
    print(f"Site généré dans {OUT}/ : {len(recs)} recommandations, {len(eps)} épisodes. Ouvre {OUT / 'index.html'}")


main()
