"""Étape 9 — Génère le site statique (lecture seule) dans site/ à partir de data/final/recommandations.json.

RÈGLE : ce site reproduit les maquettes validées (maquettes/*.dc.html). Toute modification demandée = maquettes d'abord.
Pages : index.html (accueil), episodes.html, episode/<id>.html, personne/<slug>.html, a-propos.html.
Aucune transcription : titres, résumés et citations de 25 mots maximum. Les liens « ▶ mm:ss » ouvrent la page Acast de l'épisode.
Usage : python build_site.py   puis   python -m http.server 8010 -d site
"""
import html, json, re, shutil, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import theme

sys.stdout.reconfigure(encoding="utf-8")
DATA = Path("data")
OUT = Path("site")
COUL = {"Etienne": "#2447D6", "Camille": "#B3125B", "Clément": "#0B7A5B"}
SLUG = {"Etienne": "etienne", "Camille": "camille", "Clément": "clement"}
ELLE = {"Etienne": "il", "Camille": "elle", "Clément": "il"}
TYPES = {"film": "Film", "serie": "Série", "musique": "Musique", "livre": "Livre", "bd": "BD", "jeu_video": "Jeu vidéo",
         "podcast": "Podcast", "spectacle": "Spectacle", "produit": "Produit", "autre": "Autre"}
PLURIEL = {"film": "films", "serie": "séries", "musique": "musiques", "livre": "livres", "bd": "BD", "jeu_video": "jeux vidéo",
           "podcast": "podcasts", "spectacle": "spectacles", "produit": "produits", "autre": "autres"}
GROUPES = {"Séries & films": ["film", "serie"], "Musique": ["musique"], "Livres & BD": ["livre", "bd"], "Jeux": ["jeu_video"]}
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
TIP = "Écouter l'extrait sur Acast (le timestamp est approximatif : vous pouvez avoir à reculer d'1 minute pour trouver l'extrait)"
e = html.escape

# ---- styles repris tels quels des maquettes
FONTS = "https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&display=swap"
SG = "font-family:'Space Grotesk',sans-serif;font-weight:700"
BADGE = "font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;background:#FFD23F"
BTN_ECOUTER = ("display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 14px;font-size:15px;font-weight:700;"
               "background:#14131A;color:#FFFFFF;text-decoration:none;border:2px solid #14131A")
FOOT_A = "Résumés écrits par nos soins. Citations de 25 mots maximum. Aucune transcription n'est publiée."
FOOT_MAIN = "Projet personnel, non commercial. Aucune transcription n'est publiée : seulement des titres, des résumés et de courtes citations."
FOOT_TMDB = "Données sur les films et séries : TMDB. This product uses the TMDB API but is not endorsed or certified by TMDB."


def cle(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", "", "".join(c for c in s if not unicodedata.combining(c)))


def date_fr(d: str) -> str:
    a, m, j = d.split("-")
    return f"{int(j)} {MOIS[int(m) - 1]} {a}"


def mmss(s: float) -> str:
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


def num_bonus(t: str):
    m = re.search(r"Bonus #(\d+)", t or "")
    return m.group(1) if m else None


def titre_court(t: str) -> str:
    return re.sub(r"^300% (Bonus #\d+ : )?", "", t or "")


def lien_acast(guid: str) -> str:
    return f"https://shows.acast.com/300-plaisir/episodes/{guid}"


def bouton_ecouter(guid: str, t: str, extra: str = "") -> str:
    return (f'<a href="{lien_acast(guid)}" target="_blank" rel="noopener" title="{e(TIP)}" aria-label="{e(TIP)}" '
            f'style="align-self:flex-start;{extra}{BTN_ECOUTER}">▶ {t}</a>')


def page(titre: str, corps: str, actif: str, prefixe: str = "", pied: str = FOOT_A, script: str = "") -> str:
    def lien(href, nom, cle_):
        return f'<a href="{prefixe}{href}"{" style=\"font-weight:600\" aria-current=\"page\"" if actif == cle_ else ""}>{nom}</a>'
    return theme.variabiliser(f"""<!doctype html>
<html lang="fr"><head>{theme.SCRIPT_TETE}<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>300% Plaisir — {e(titre)}</title>
<link rel="stylesheet" href="{FONTS}">
<style>body{{margin:0;font-family:Inter,system-ui,sans-serif;color:#14131A;background:#FFFFFF}}a{{color:#14131A}}a:hover{{color:#2447D6}}
:focus-visible{{outline:3px solid #2447D6;outline-offset:2px}}.sr{{position:absolute;left:-9999px}}@@CSS_THEME@@</style></head><body>
<div style="min-height:100vh;box-sizing:border-box;display:flex;flex-direction:column">
<header style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px;padding:20px 48px;border-bottom:2px solid #14131A">
<a href="{prefixe}index.html" style="display:flex;align-items:center;gap:12px;text-decoration:none">
<span style="background:#FFD23F;color:#14131A;{SG};font-size:22px;padding:4px 10px;border:2px solid #14131A">300%</span>
<span style="{SG};font-size:22px">Plaisir · l'index</span></a>
<nav style="display:flex;flex-wrap:wrap;align-items:center;gap:28px;font-weight:500;font-size:16px">{lien('index.html', 'Recommandations', 'reco')}{lien('episodes.html', 'Épisodes', 'ep')}{lien('personne/camille.html', 'Les trois', 'pers')}{lien('a-propos.html', 'À propos', 'apropos')}{theme.BOUTON.format(texte='☾ Sombre')}</nav></header>
{corps}
<footer style="margin-top:auto;padding:28px 48px;border-top:2px solid #14131A;display:flex;flex-wrap:wrap;gap:12px 32px;font-size:13px;color:#3B3A45;line-height:1.5"><span>{pied}</span><span>{FOOT_TMDB}</span></footer>
</div>{script}{theme.SCRIPT_BOUTON}</body></html>""").replace("@@CSS_THEME@@", theme.css())


def js_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def charger() -> tuple[list[dict], dict, dict]:
    d = json.loads((DATA / "final" / "recommandations.json").read_text(encoding="utf-8"))
    eps = {x["id"]: x for x in json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))}
    recs = [r for r in d["recommandations"] if r.get("recommandeur") in COUL]
    return recs, eps, d


# ===================================================================== ACCUEIL (Main.dc.html)
def build_accueil(recs, eps):
    positives = [r for r in recs if r["avis"] != "negatif"]
    par_ep = defaultdict(list)
    for r in positives:
        par_ep[r["episode"]].append(r)
    ordre_ep = sorted(par_ep, key=lambda i: (eps[i]["date"], i), reverse=True)

    travaux = defaultdict(list)
    for r in positives:
        travaux[(cle(r["titre_fr"]), r["kind"])].append(r)
    fiches = []
    for lst in travaux.values():
        lst.sort(key=lambda r: (r["date"], r["episode"]), reverse=True)
        r = lst[0]
        quis = [p for p in COUL if any(x["recommandeur"] == p for x in lst)]
        meta = " · ".join(str(x) for x in (r.get("createur"), r.get("annee")) if x) or (f"cité dans {len(lst)} épisodes" if len(lst) > 1 else "")
        num = num_bonus(r["episode_titre"])
        fiches.append({"t": r["titre_fr"], "k": r["kind"], "tl": TYPES.get(r["kind"], r["kind"]), "m": meta,
                       "c": next((x["citation"] for x in lst if x.get("citation")), ""), "q": quis, "e": r["episode"],
                       "el": (f"{len({x['episode'] for x in lst})} épisodes" if len({x["episode"] for x in lst}) > 1 else (f"Bonus #{num}" if num else "")),
                       "d": r["date"], "n": len(lst)})

    unes = ""
    for i in ordre_ep[:3]:
        rs = sorted(par_ep[i], key=lambda r: r["t_titre"])
        titres = ", ".join(r["titre_fr"] for r in rs[:3]) + ("…" if len(rs) > 3 else "")
        unes += (f'<a href="episode/{i}.html" style="display:flex;flex-direction:column;gap:10px;border:2px solid #14131A;padding:20px;text-decoration:none;color:#14131A;background:#FFD23F">'
                 f'<span style="font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase">{date_fr(eps[i]["date"])}</span>'
                 f'<span style="{SG};font-size:22px;line-height:1.2">{e(eps[i]["titre"].replace("300% ", ""))}</span>'
                 f'<span style="font-size:15px;line-height:1.4">{len(rs)} recommandation{"s" if len(rs) > 1 else ""} : {e(titres)}</span></a>')

    quoi = '<span style="font-weight:600;font-size:14px;color:#3B3A45;margin-right:4px">Quoi ?</span><span id="quoi" style="display:contents"></span>'
    corps = f"""
<section style="padding:56px 48px 32px;display:flex;flex-direction:column;gap:20px;max-width:1100px">
<h1 style="margin:0;{SG};font-size:56px;line-height:1.05">Tout ce qui a fait plaisir à Etienne, Camille et Clément.</h1>
<p style="margin:0;font-size:20px;line-height:1.5;color:#3B3A45;max-width:760px">{len(par_ep)} mini-zodes, {len(positives)} recommandations : séries, livres, musique, jeux vidéo, BD… avec qui l'a dit, quand, et pourquoi.</p>
<form id="rech" style="display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-top:8px">
<label for="q" class="sr">Rechercher une œuvre</label>
<input id="q" type="text" placeholder="Rechercher une œuvre, un auteur, un artiste…" style="flex:1 1 380px;min-width:0;font:inherit;font-size:18px;padding:14px 16px;border:2px solid #14131A;background:#FFFFFF;color:#14131A">
<button type="submit" style="font:inherit;font-weight:600;font-size:18px;padding:14px 28px;background:#14131A;color:#FFFFFF;border:2px solid #14131A;cursor:pointer">Chercher</button></form></section>
<section style="padding:8px 48px 8px;display:flex;flex-direction:column;gap:14px">
<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:8px">
<h2 style="margin:0;{SG};font-size:28px">À la une : les derniers épisodes</h2>
<a href="episodes.html" style="font-size:15px;font-weight:600">Tous les épisodes ({len(par_ep)}) →</a></div>
<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px">{unes}</div></section>
<section style="padding:40px 48px 8px;display:flex;flex-direction:column;gap:18px">
<h2 style="margin:0;{SG};font-size:28px">Toutes les recommandations</h2>
<div style="display:flex;flex-wrap:wrap;gap:20px 28px;align-items:center">
<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center"><span style="font-weight:600;font-size:14px;color:#3B3A45;margin-right:4px">Qui ?</span><span id="qui" style="display:contents"></span></div>
<div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">{quoi}</div></div>
<div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px">
<div id="compteur" aria-live="polite" style="font-size:15px;color:#3B3A45"></div>
<div style="display:flex;flex-wrap:wrap;gap:16px;align-items:center">
<label style="font-size:14px;font-weight:600;color:#3B3A45;display:flex;align-items:center;gap:8px">Trier par
<select id="tri" style="font:inherit;font-size:15px;padding:8px 10px;border:2px solid #14131A;background:#FFFFFF;color:#14131A"><option value="recent">Plus récentes</option><option value="titre">Titre (A à Z)</option><option value="citees">Plus citées</option></select></label>
<div style="display:flex" role="group" aria-label="Affichage"><span id="vue" style="display:contents"></span></div></div></div>
<div id="resultats"></div>
<nav id="pagination" aria-label="Pagination" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;padding-top:8px"></nav>
<div style="text-align:center;font-size:13px;color:#3B3A45;padding-bottom:40px">25 recommandations par page</div></section>"""

    script = """<script>
const F=__F__, COUL=__COUL__, GROUPES=__GROUPES__, PAGE=25, SG="font-family:'Space Grotesk',sans-serif;font-weight:700";
const etat={qui:'Tous',quoi:'Tout',q:'',tri:'recent',vue:'liste',page:1};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const norm=s=>String(s||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
const btn=(nom,actif,c,k)=>`<button type="button" data-${k}="${esc(nom)}" style="font:inherit;font-weight:600;font-size:15px;padding:8px 16px;min-height:44px;border:2px solid ${c};background:${actif?c:'#FFFFFF'};color:${actif?'#FFFFFF':c};cursor:pointer" aria-pressed="${actif}">${esc(nom)}</button>`;
const quis=f=>f.q.map((n,i)=>`<span style="color:${COUL[n]}">${esc(n)}${i<f.q.length-1?' &amp;':''}</span>`).join('');
function filtrer(){let l=F.filter(f=>(etat.qui==='Tous'||f.q.includes(etat.qui))&&(etat.quoi==='Tout'||GROUPES[etat.quoi].includes(f.k))&&
  (!etat.q||norm(f.t+' '+f.m+' '+f.c).includes(norm(etat.q))));
 const t=etat.tri;l.sort(t==='titre'?(a,b)=>a.t.localeCompare(b.t,'fr'):t==='citees'?(a,b)=>b.n-a.n||b.d.localeCompare(a.d):(a,b)=>b.d.localeCompare(a.d)||a.t.localeCompare(b.t,'fr'));return l}
function ligne(f){return `<a href="episode/${esc(f.e)}.html" style="display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;padding:12px 18px;border-top:1px solid #E4E2EA;text-decoration:none;color:#14131A">
<span style="flex:1 1 320px;min-width:0;display:flex;flex-direction:column"><span style="${SG};font-size:18px;line-height:1.2">${esc(f.t)}</span><span style="font-size:13px;color:#3B3A45">${esc(f.m)}</span></span>
<span style="flex:0 0 110px"><span style="font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;background:#FFD23F;padding:3px 7px">${esc(f.tl)}</span></span>
<span style="flex:0 0 190px;font-size:15px;font-weight:600;display:flex;flex-wrap:wrap;gap:0 6px">${quis(f)}</span>
<span style="flex:0 0 130px;font-size:14px;color:#3B3A45">${esc(f.el)}</span></a>`}
function carte(f){return `<article style="border:2px solid #14131A;padding:22px;display:flex;flex-direction:column;gap:10px;background:#FFFFFF">
<div style="display:flex;justify-content:space-between;align-items:center;gap:8px"><span style="font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;background:#FFD23F;padding:4px 8px">${esc(f.tl)}</span><span style="font-size:13px;color:#3B3A45">${esc(f.el)}</span></div>
<h3 style="margin:0;${SG};font-size:24px;line-height:1.15">${esc(f.t)}</h3><div style="font-size:14px;color:#3B3A45">${esc(f.m)}</div>
${f.c?`<p style="margin:0;font-size:15px;line-height:1.5">« ${esc(f.c)} »</p>`:''}
<div style="margin-top:auto;padding-top:8px;border-top:1px solid #E4E2EA;font-size:15px;font-weight:600;display:flex;flex-wrap:wrap;gap:0 6px">${quis(f)}</div></article>`}
function pagination(P){const num=(p,a)=>a?`<span style="padding:10px 16px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;background:#14131A;color:#FFFFFF;font-weight:600" aria-current="page">${p}</span>`:
 `<button type="button" data-p="${p}" style="font:inherit;padding:10px 16px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;border:2px solid #14131A;background:#fff;cursor:pointer">${p}</button>`;
 const g=(txt,p,ok,bold)=>ok?`<button type="button" data-p="${p}" style="font:inherit;padding:10px 14px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;border:2px solid #14131A;background:#fff;cursor:pointer;${bold?'font-weight:600':''}">${txt}</button>`:
 `<span style="padding:10px 14px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;border:2px solid #C9C7D1;color:#3B3A45">${txt}</span>`;
 if(P<=1)return '';let h=g('← Précédent',etat.page-1,etat.page>1,false);const pages=new Set([1,2,3,P-1,P,etat.page-1,etat.page,etat.page+1].filter(p=>p>=1&&p<=P));
 let prec=0;[...pages].sort((a,b)=>a-b).forEach(p=>{if(prec&&p>prec+1)h+='<span style="padding:10px 6px">…</span>';h+=num(p,p===etat.page);prec=p});
 return h+g('Suivant →',etat.page+1,etat.page<P,true)}
function rendre(){const l=filtrer(),P=Math.max(1,Math.ceil(l.length/PAGE));etat.page=Math.min(etat.page,P);const v=l.slice((etat.page-1)*PAGE,etat.page*PAGE);
 const nrec=l.reduce((s,f)=>s+f.n,0);
 document.getElementById('compteur').textContent=nrec+' recommandation'+(nrec>1?'s':'')+' · '+l.length+' œuvre'+(l.length>1?'s':'')+' · page '+etat.page+' sur '+P;
 document.getElementById('qui').innerHTML=['Tous','Etienne','Camille','Clément'].map(n=>btn(n,etat.qui===n,n==='Tous'?'#14131A':COUL[n],'qui')).join('');
 document.getElementById('quoi').innerHTML=['Tout',...Object.keys(GROUPES)].map(n=>`<button type="button" data-quoi="${esc(n)}" aria-pressed="${etat.quoi===n}" style="font:inherit;font-size:15px;font-weight:500;padding:10px 16px;min-height:44px;border:2px solid ${etat.quoi===n?'#14131A':'#C9C7D1'};background:#fff;color:${etat.quoi===n?'#14131A':'#3B3A45'};cursor:pointer">${esc(n)}</button>`).join('');
 const bv=(n,k)=>`<button type="button" data-vue="${k}" aria-pressed="${etat.vue===k}" style="font:inherit;font-weight:600;font-size:15px;padding:8px 16px;min-height:44px;border:2px solid #14131A;${k==='cartes'?'border-left:none;':''}background:${etat.vue===k?'#14131A':'#FFFFFF'};color:${etat.vue===k?'#FFFFFF':'#14131A'};cursor:pointer">${n}</button>`;
 document.getElementById('vue').innerHTML=bv('Liste','liste')+bv('Cartes','cartes');
 document.getElementById('resultats').innerHTML=!v.length?'<div style="padding:24px;border:2px dashed #C9C7D1">Aucune recommandation ne correspond à ces filtres.</div>':
  etat.vue==='liste'?`<div style="border:2px solid #14131A"><div style="display:flex;flex-wrap:wrap;gap:12px;padding:10px 18px;background:#14131A;color:#FFFFFF;font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase"><span style="flex:1 1 320px">Œuvre</span><span style="flex:0 0 110px">Type</span><span style="flex:0 0 190px">Qui</span><span style="flex:0 0 130px">Épisode</span></div>${v.map(ligne).join('')}</div>`:
  `<div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px">${v.map(carte).join('')}</div>`;
 document.getElementById('pagination').innerHTML=pagination(P);
 document.querySelectorAll('[data-qui]').forEach(b=>b.onclick=()=>{etat.qui=b.dataset.qui;etat.page=1;rendre()});
 document.querySelectorAll('[data-quoi]').forEach(b=>b.onclick=()=>{etat.quoi=b.dataset.quoi;etat.page=1;rendre()});
 document.querySelectorAll('[data-vue]').forEach(b=>b.onclick=()=>{etat.vue=b.dataset.vue;rendre()});
 document.querySelectorAll('[data-p]').forEach(b=>b.onclick=()=>{etat.page=+b.dataset.p;rendre();window.scrollTo({top:document.getElementById('resultats').offsetTop-120})})}
document.getElementById('tri').onchange=ev=>{etat.tri=ev.target.value;etat.page=1;rendre()};
document.getElementById('q').oninput=ev=>{etat.q=ev.target.value.trim();etat.page=1;rendre()};
document.getElementById('rech').onsubmit=ev=>{ev.preventDefault();etat.q=document.getElementById('q').value.trim();etat.page=1;rendre()};
rendre();</script>""".replace("__F__", js_json(fiches)).replace("__COUL__", js_json(COUL)).replace("__GROUPES__", js_json(GROUPES))
    (OUT / "index.html").write_text(page("Accueil", corps, "reco", pied=FOOT_MAIN, script=script), encoding="utf-8")
    return par_ep, ordre_ep


# ===================================================================== ÉPISODES (Episodes.dc.html)
def build_episodes(par_ep, ordre_ep, eps, tous_recs):
    donnees = []
    for i in ordre_ep:
        rs = sorted(par_ep[i], key=lambda r: r["t_titre"])
        pers = Counter(r["recommandeur"] for r in rs)
        t = eps[i]["titre"]
        donnees.append({"id": i, "num": num_bonus(t) or "", "titre": titre_court(t) or t, "date": date_fr(eps[i]["date"]),
                        "dur": round(eps[i]["duree_s"] / 60), "n": len(rs), "pers": {p: pers[p] for p in COUL if pers[p]},
                        "tit": [r["titre_fr"] for r in rs]})
    corps = f"""
<section style="padding:48px 48px 16px;display:flex;flex-direction:column;gap:14px;max-width:960px">
<h1 style="margin:0;{SG};font-size:52px;line-height:1.05">Les épisodes</h1>
<p style="margin:0;font-size:19px;line-height:1.5;color:#3B3A45">{len(donnees)} mini-zodes, du plus récent au plus ancien. Cliquez sur un épisode pour voir qui a recommandé quoi, et à quel moment.</p>
<div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:6px"><label for="qe" class="sr">Rechercher un épisode</label>
<input id="qe" type="text" placeholder="Rechercher un épisode ou une œuvre…" style="flex:1 1 360px;min-width:0;font:inherit;font-size:17px;padding:12px 14px;border:2px solid #14131A;background:#FFFFFF;color:#14131A"></div></section>
<section style="padding:16px 48px 8px;display:flex;flex-wrap:wrap;gap:8px;align-items:center"><span style="font-weight:600;font-size:14px;color:#3B3A45;margin-right:4px">Avec une recommandation de</span><span id="qui" style="display:contents"></span></section>
<section style="padding:16px 48px 24px;display:flex;flex-direction:column;gap:18px"><div id="liste" style="display:flex;flex-direction:column;gap:18px"></div>
<nav id="pagination" aria-label="Pagination" style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:center;padding-top:8px"></nav>
<div style="text-align:center;font-size:13px;color:#3B3A45">12 épisodes par page</div></section>"""
    script = """<script>
const E=__E__, COUL=__COUL__, PAGE=12, SG="font-family:'Space Grotesk',sans-serif;font-weight:700";
const etat={qui:'Tous',q:'',page:1};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const norm=s=>String(s||'').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
function carte(e){return `<a href="episode/${esc(e.id)}.html" style="display:flex;flex-wrap:wrap;gap:16px 28px;border:2px solid #14131A;padding:22px 24px;text-decoration:none;color:#14131A;background:#FFFFFF">
<div style="flex:0 0 120px;display:flex;flex-direction:column;gap:4px"><span style="${SG};font-size:34px;line-height:1">${e.num?'#'+esc(e.num):''}</span><span style="font-size:13px;color:#3B3A45">${esc(e.date)}</span><span style="font-size:13px;color:#3B3A45">environ ${e.dur} min</span></div>
<div style="flex:1 1 420px;min-width:0;display:flex;flex-direction:column;gap:10px"><span style="${SG};font-size:24px;line-height:1.2">${esc(e.titre)}</span><span style="font-size:15px;line-height:1.5;color:#3B3A45">${esc(e.tit.slice(0,3).join(' · '))}${e.tit.length>3?' …':''}</span></div>
<div style="flex:0 0 210px;display:flex;flex-direction:column;gap:6px;align-items:flex-start"><span style="font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;background:#FFD23F;padding:4px 8px">${e.n} recommandation${e.n>1?'s':''}</span>
${Object.entries(e.pers).map(([n,k])=>`<span style="font-size:15px;font-weight:600;color:${COUL[n]}">${esc(n)} · ${k}</span>`).join('')}</div></a>`}
function pagination(P){if(P<=1)return '';const g=(t,p,ok,b)=>ok?`<button type="button" data-p="${p}" style="font:inherit;padding:10px 14px;min-height:44px;box-sizing:border-box;border:2px solid #14131A;background:#fff;cursor:pointer;${b?'font-weight:600':''}">${t}</button>`:'';
 let h=g('← Précédent',etat.page-1,etat.page>1,false);for(let p=1;p<=P;p++)h+=p===etat.page?`<span style="padding:10px 16px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;background:#14131A;color:#FFFFFF;font-weight:600" aria-current="page">${p}</span>`:`<button type="button" data-p="${p}" style="font:inherit;padding:10px 16px;min-height:44px;box-sizing:border-box;border:2px solid #14131A;background:#fff;cursor:pointer">${p}</button>`;
 return h+g('Suivant →',etat.page+1,etat.page<P,true)}
function rendre(){const l=E.filter(e=>(etat.qui==='Tous'||e.pers[etat.qui]>0)&&(!etat.q||norm(e.titre+' '+e.tit.join(' ')).includes(norm(etat.q))));
 const P=Math.max(1,Math.ceil(l.length/PAGE));etat.page=Math.min(etat.page,P);
 document.getElementById('liste').innerHTML=l.length?l.slice((etat.page-1)*PAGE,etat.page*PAGE).map(carte).join(''):'<div style="padding:24px;border:2px dashed #C9C7D1">Aucun épisode ne correspond.</div>';
 document.getElementById('pagination').innerHTML=pagination(P);
 document.getElementById('qui').innerHTML=['Tous','Etienne','Camille','Clément'].map(n=>{const c=n==='Tous'?'#14131A':COUL[n],a=etat.qui===n;return `<button type="button" data-qui="${n}" aria-pressed="${a}" style="font:inherit;font-weight:600;font-size:15px;padding:8px 16px;min-height:44px;border:2px solid ${c};background:${a?c:'#FFFFFF'};color:${a?'#FFFFFF':c};cursor:pointer">${n}</button>`}).join('');
 document.querySelectorAll('[data-qui]').forEach(b=>b.onclick=()=>{etat.qui=b.dataset.qui;etat.page=1;rendre()});
 document.querySelectorAll('[data-p]').forEach(b=>b.onclick=()=>{etat.page=+b.dataset.p;rendre();window.scrollTo(0,0)})}
document.getElementById('qe').oninput=ev=>{etat.q=ev.target.value.trim();etat.page=1;rendre()};rendre();</script>""".replace("__E__", js_json(donnees)).replace("__COUL__", js_json(COUL))
    (OUT / "episodes.html").write_text(page("Les épisodes", corps, "ep", script=script), encoding="utf-8")


# ===================================================================== PAGE ÉPISODE (Episode.dc.html)
def frise(ep: str):
    f = DATA / "segments" / f"{ep}.json"
    if not f.exists():
        return ""
    segs = json.loads(f.read_text(encoding="utf-8"))
    blocs = []  # fusion des segments consécutifs du même intervenant
    fin = 0.0
    for s in segs:
        d0, d1 = max(s["t_start"], fin), s["t_end"]
        if d1 <= d0:
            continue
        qui = s["speaker"] if s["speaker"] in COUL else None
        if blocs and blocs[-1]["qui"] == qui:
            blocs[-1]["fin"] = d1
        else:
            blocs.append({"qui": qui, "deb": d0, "fin": d1})
        fin = d1
    # lissage : un petit bloc (< 25 s) coincé entre deux blocs du même intervenant est du bruit de découpage
    changed = True
    while changed:
        changed = False
        for k in range(1, len(blocs) - 1):
            if blocs[k]["fin"] - blocs[k]["deb"] < 25 and blocs[k - 1]["qui"] == blocs[k + 1]["qui"] and blocs[k - 1]["qui"]:
                blocs[k - 1]["fin"] = blocs[k + 1]["fin"]
                del blocs[k:k + 2]
                changed = True
                break
    total = blocs[-1]["fin"] - blocs[0]["deb"] if blocs else 0
    if total <= 0:
        return ""
    barres = "".join(f'<div style="flex:{(b["fin"] - b["deb"]) / total * 100:.1f};background:{COUL.get(b["qui"], "#E4E2EA")}"></div>' for b in blocs)
    legende = "".join(f'<span><b style="color:{COUL[b["qui"]]}">{b["qui"]}</b> {mmss(b["deb"])} – {mmss(b["fin"])}</span>' for b in blocs if b["qui"])
    aria = "Chronologie : " + ", ".join(f'{b["qui"] or "intro ou pub"} de {mmss(b["deb"])} à {mmss(b["fin"])}' for b in blocs)
    return f"""<section style="padding:32px 48px 8px;display:flex;flex-direction:column;gap:12px;max-width:1184px">
<h2 style="margin:0;{SG};font-size:22px">Qui parle quand</h2>
<div role="img" aria-label="{e(aria)}" style="display:flex;height:44px;border:2px solid #14131A">{barres}</div>
<div style="display:flex;flex-wrap:wrap;gap:20px;font-size:14px;color:#3B3A45">{legende}<span>Intro et pub : en gris</span><span>Horaires dans notre fichier audio, environ 1 minute de moins qu'à l'écoute (pubs)</span></div></section>"""


def build_episode_pages(par_ep, ordre_ep, eps):
    chrono = sorted(par_ep, key=lambda i: (eps[i]["date"], i))
    for i in par_ep:
        rs = sorted(par_ep[i], key=lambda r: r["t_titre"])
        t, guid = eps[i]["titre"], eps[i]["guid"]
        suivant = chrono[chrono.index(i) + 1] if chrono.index(i) + 1 < len(chrono) else None
        bout_suiv = ""
        if suivant:
            ns = num_bonus(eps[suivant]["titre"])
            bout_suiv = f'<a href="{suivant}.html" style="font-weight:600;font-size:16px;padding:12px 22px;border:2px solid #14131A;text-decoration:none">Épisode suivant : {"Bonus #" + ns if ns else titre_court(eps[suivant]["titre"])} →</a>'
        arts = ""
        for r in rs:
            c = COUL[r["recommandeur"]]
            meta = " · ".join(str(x) for x in (r.get("createur"), r.get("annee")) if x)
            arts += f"""<article style="display:flex;flex-wrap:wrap;gap:20px 32px;border:2px solid #14131A;border-left:12px solid {c};padding:24px">
<div style="flex:0 0 150px;display:flex;flex-direction:column;gap:6px"><span style="font-size:18px;font-weight:700;color:{c}">{r['recommandeur']}</span>
{bouton_ecouter(guid, mmss(r['t_affiche']), 'margin:2px 0;')}<span style="{BADGE};padding:4px 8px;align-self:flex-start">{e(TYPES.get(r['kind'], r['kind']))}</span></div>
<div style="flex:1 1 520px;min-width:0;display:flex;flex-direction:column;gap:10px"><h3 style="margin:0;{SG};font-size:28px;line-height:1.15">{e(r['titre_fr'])}</h3>
{f'<div style="font-size:15px;color:#3B3A45">{e(meta)}</div>' if meta else ''}
{f'<p style="margin:0;font-size:17px;line-height:1.55">{e(r["resume"])}</p>' if r.get('resume') else ''}
{f'<p style="margin:0;font-size:16px;line-height:1.5;padding-left:14px;border-left:3px solid #C9C7D1;color:#3B3A45">« {e(r["citation"])} »</p>' if r.get('citation') else ''}</div></article>"""
        n = len(rs)
        corps = f"""
<section style="padding:40px 48px 8px;display:flex;flex-direction:column;gap:14px;max-width:1000px">
<a href="../episodes.html" style="font-size:15px;font-weight:500">← Tous les épisodes</a>
<div style="font-size:14px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:#3B3A45">Mini-zode · {date_fr(eps[i]['date'])} · environ {round(eps[i]['duree_s'] / 60)} min</div>
<h1 style="margin:0;{SG};font-size:48px;line-height:1.08">{e(t)}</h1>
<div style="display:flex;flex-wrap:wrap;gap:12px;margin-top:8px"><a href="{lien_acast(guid)}" target="_blank" rel="noopener" style="font-weight:600;font-size:16px;padding:12px 22px;background:#14131A;color:#FFFFFF;text-decoration:none;border:2px solid #14131A">Écouter l'épisode</a>{bout_suiv}</div></section>
{frise(i)}
<section style="padding:24px 48px 56px;display:flex;flex-direction:column;gap:24px;max-width:1184px"><h2 style="margin:0;{SG};font-size:22px">{'La recommandation' if n == 1 else f'Les {n} recommandations'}</h2>{arts}</section>"""
        (OUT / "episode" / f"{i}.html").write_text(page(titre_court(t), corps, "ep", "../"), encoding="utf-8")


# ===================================================================== PAGE PERSONNE (Personne.dc.html)
def build_personnes(recs):
    for nom, c in COUL.items():
        rs = [r for r in recs if r["recommandeur"] == nom]
        pos = [r for r in rs if r["avis"] != "negatif"]
        flops = [r for r in rs if r["avis"] == "negatif"]
        types = Counter(r["kind"] for r in pos)
        mx = max(types.values()) if types else 1
        tops = [PLURIEL[k] for k, _ in types.most_common(3)]
        phrase = ""
        if tops:
            phrase = f" : surtout des {tops[0]}" + (f" et des {tops[1]}" if len(tops) > 1 else "") + (f", puis des {tops[2]}" if len(tops) > 2 else "")
        choix = "".join(f'<a href="{SLUG[n]}.html" style="font-weight:600;font-size:15px;padding:8px 16px;min-height:44px;box-sizing:border-box;display:inline-flex;align-items:center;border:2px solid {k};'
                        f'{"background:" + k + ";color:#FFFFFF;" if n == nom else "color:" + k + ";"}text-decoration:none">{n}</a>' for n, k in COUL.items())
        barres = "".join(f'<div style="display:flex;align-items:center;gap:12px"><span style="flex:0 0 110px;font-size:15px;font-weight:500">{TYPES.get(k, k)}</span>'
                         f'<div style="flex:1 1 auto;min-width:0;background:#F2F0F6;height:22px"><div style="width:{round(n / mx * 100)}%;height:22px;background:{c}"></div></div>'
                         f'<span style="flex:0 0 28px;text-align:right;font-size:15px;font-weight:600">{n}</span></div>' for k, n in types.most_common())
        coeurs = ""
        for r in sorted(pos, key=lambda x: (x["date"], x["episode"]), reverse=True)[:8]:
            cit = f'<span style="font-size:15px;color:#3B3A45">« {e(r["citation"])} »</span>' if r.get("citation") else ""
            num = num_bonus(r["episode_titre"])
            coeurs += (f'<div style="display:flex;flex-direction:column;gap:6px;border:2px solid #14131A;padding:18px 20px;color:#14131A">'
                       f'<div style="display:flex;justify-content:space-between;gap:8px"><span style="{BADGE};padding:3px 8px">{e(TYPES.get(r["kind"], r["kind"]))}</span><span style="font-size:13px;color:#3B3A45">{"Bonus #" + num if num else ""}</span></div>'
                       f'<a href="../episode/{r["episode"]}.html" style="{SG};font-size:22px;line-height:1.2;text-decoration:none">{e(r["titre_fr"])}</a>{cit}{bouton_ecouter(r["guid"], mmss(r["t_affiche"]))}</div>')
        bloc_flops = ""
        if flops:
            lignes = ""
            for rang, r in enumerate(sorted(flops, key=lambda x: (x["date"], x["episode"]), reverse=True), 1):
                num = num_bonus(r["episode_titre"])
                cit = f'<span style="font-size:15px;line-height:1.45">« {e(r["citation"])} »</span>' if r.get("citation") else ""
                lignes += (f'<div style="display:flex;gap:16px;align-items:flex-start;background:#FFFFFF;border:2px solid #14131A;padding:16px 18px">'
                           f'<span style="flex:0 0 36px;height:36px;display:flex;align-items:center;justify-content:center;{SG};font-size:20px;background:#14131A;color:#FFFFFF">{rang}</span>'
                           f'<div style="display:flex;flex-direction:column;gap:4px;min-width:0"><span style="{SG};font-size:20px;line-height:1.2">{e(r["titre_fr"])}</span>{cit}'
                           f'<span style="font-size:13px;color:#3B3A45">{e(TYPES.get(r["kind"], r["kind"]))} · {"Bonus #" + num if num else ""}</span>{bouton_ecouter(r["guid"], mmss(r["t_affiche"]))}</div></div>')
            bloc_flops = (f'<div style="flex:1 1 440px;min-width:0;display:flex;flex-direction:column;gap:16px;background:#FFD23F;border:2px solid #14131A;padding:28px">'
                          f'<h2 style="margin:0;{SG};font-size:28px">Le palmarès des flops</h2><p style="margin:0;font-size:15px;line-height:1.5">Ce que {nom} n\'a pas aimé du tout. Dans ses propres mots.</p>'
                          f'{lignes}<p style="margin:0;font-size:13px;line-height:1.5">Les avis négatifs sont relus avant d\'apparaître ici.</p></div>')
        corps = f"""
<section style="padding:40px 48px 16px;display:flex;flex-direction:column;gap:12px"><div style="display:flex;flex-wrap:wrap;gap:10px">{choix}</div>
<h1 style="margin:8px 0 0;{SG};font-size:72px;line-height:1;color:{c}">{nom}</h1>
<p style="margin:0;font-size:20px;line-height:1.5;color:#3B3A45;max-width:720px">{len(pos)} recommandation{"s" if len(pos) > 1 else ""} repérée{"s" if len(pos) > 1 else ""} dans les mini-zodes{phrase}.</p></section>
<section style="padding:16px 48px 8px;max-width:1184px;display:flex;flex-direction:column;gap:12px"><h2 style="margin:0;{SG};font-size:22px">Ce qu'{ELLE[nom]} recommande le plus</h2><div style="display:flex;flex-direction:column;gap:8px">{barres}</div></section>
<section style="padding:32px 48px 56px;display:flex;flex-wrap:wrap;gap:32px;align-items:flex-start">
<div style="flex:1 1 440px;min-width:0;display:flex;flex-direction:column;gap:16px"><h2 style="margin:0;{SG};font-size:28px">Ses coups de cœur</h2>{coeurs}</div>{bloc_flops}</section>"""
        (OUT / "personne" / f"{SLUG[nom]}.html").write_text(page(nom, corps, "pers", "../"), encoding="utf-8")


def build_apropos():
    corps = f"""<section style="padding:48px 48px 56px;display:flex;flex-direction:column;gap:14px;max-width:860px">
<h1 style="margin:0;{SG};font-size:52px;line-height:1.05">À propos</h1>
<p style="margin:0;font-size:19px;line-height:1.5;color:#3B3A45">Cet index recense, épisode par épisode, ce que les trois animateurs de 300% Plaisir recommandent dans leurs mini-zodes (les « bonus »).</p>
<h2 style="margin:12px 0 0;{SG};font-size:22px">Comment ça marche</h2><p style="margin:0;font-size:17px;line-height:1.55">Les épisodes sont transcrits automatiquement, découpés par voix, puis un programme repère les recommandations. Elles sont ensuite relues et corrigées. Il peut rester des erreurs : titre mal orthographié, mauvais intervenant, année approximative.</p>
<h2 style="margin:12px 0 0;{SG};font-size:22px">Les heures affichées</h2><p style="margin:0;font-size:17px;line-height:1.55">L'heure est approximative. Elle sert de repère sur la page Acast de l'épisode : selon les publicités insérées, il faudra peut-être reculer d'environ une minute.</p>
<h2 style="margin:12px 0 0;{SG};font-size:22px">Droits</h2><p style="margin:0;font-size:17px;line-height:1.55">Aucune transcription n'est publiée : seulement des titres, des résumés écrits par nos soins et de courtes citations (25 mots maximum). Projet personnel, non officiel et non commercial.</p></section>"""
    (OUT / "a-propos.html").write_text(page("À propos", corps, "apropos"), encoding="utf-8")


def main():
    recs, eps, _ = charger()
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "episode").mkdir(parents=True)
    (OUT / "personne").mkdir()
    par_ep, ordre_ep = build_accueil(recs, eps)
    build_episodes(par_ep, ordre_ep, eps, recs)
    build_episode_pages(par_ep, ordre_ep, eps)
    build_personnes(recs)
    build_apropos()
    print(f"Site généré dans {OUT}/ : {sum(len(v) for v in par_ep.values())} recommandations, {len(par_ep)} épisodes, "
          f"{sum(1 for r in recs if r['avis'] == 'negatif')} flops (pages personne).")


if __name__ == "__main__":
    main()
