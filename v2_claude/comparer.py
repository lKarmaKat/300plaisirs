"""Compare l'extraction Haiku (v2) à tes décisions faites à la main (sans appel API).

Produit v2_claude/comparaison.html : pour chaque cas décidé à la main, ta décision, ce qu'a trouvé
Haiku (3 passes fusionnées, et passe unique), les écarts, puis des boutons pour trancher
« qui a raison ». Tes choix sont gardés dans le navigateur et exportables en JSON.
"""
import html, json, re
from pathlib import Path
from rapidfuzz import fuzz
from fusionner import norm, DOSSIER, charger

RACINE = DOSSIER.parent
decisions = json.load(open(RACINE / "data/relecture/decisions.json", encoding="utf-8"))
EPS = sorted({k.split("|")[0] for k in decisions} | {"0090"})


def score(titres_h, t_h, e):
    best = max(fuzz.token_set_ratio(norm(a), norm(b)) for a in titres_h for b in (e["titre"], e["titre_entendu"]))
    proche = t_h is not None and abs(e["t"] - t_h) <= 45
    if best >= 85 or (proche and best >= 40):
        return best + (10 if proche else 0)
    return 0


def meilleur(titres_h, t_h, entrees):
    c = [(score(titres_h, t_h, e), e) for e in entrees]
    c = [x for x in c if x[0] > 0]
    return max(c, key=lambda x: x[0])[1] if c else None


def ecarts(d, e):
    """Différences entre ta décision (corriger/valider) et l'entrée de Haiku."""
    out = []
    if fuzz.token_set_ratio(norm(d.get("titre_fr")), norm(e["titre"])) < 85:
        out.append(f"titre : toi « {d.get('titre_fr')} » / Haiku « {e['titre']} »")
    if d.get("avis") and d["avis"] != e["avis"]:
        out.append(f"avis : toi {d['avis']} / Haiku {e['avis']}")
    if d.get("annee") and e.get("annee") and str(d["annee"]) != str(e["annee"]):
        out.append(f"année : toi {d['annee']} / Haiku {e['annee']}")
    if d.get("createur") and e.get("createur") and fuzz.token_set_ratio(norm(d["createur"]), norm(e["createur"])) < 70:
        out.append(f"créateur : toi « {d['createur']} » / Haiku « {e['createur']} »")
    return out


def fiche(e):
    if not e:
        return "<i>— rien trouvé —</i>"
    h = html.escape
    meta = " · ".join(str(x) for x in [e.get("createur"), e.get("annee"), e["kind"], e["avis"],
                                       f"{e['pourcentage_plaisir']} %" if e.get("pourcentage_plaisir") is not None else None] if x)
    votes = f" · votes {e['votes']} ({', '.join(e['passes'])})" if "votes" in e else ""
    conf = f"{e['confiance']}" + (f" — {h(e['doute'])}" if e.get("doute") else "")
    return (f"<b>{h(e['titre'])}</b> <small>({e['intervenant']}, t={e['t']} s)</small><br>{h(meta)}<br>"
            f"<small>{h(e['resume'])}</small><br><q>{h(e['citation'])}</q><br><small>confiance : {conf}{votes}</small>")


fusion = {ep: json.load(open(DOSSIER / f"data/fusion/{ep}.json", encoding="utf-8"))["entrees"] for ep in EPS}
unique = {ep: charger(ep, "unique") for ep in EPS}

lignes, utilises_f, utilises_u = [], set(), set()
stats = {"cas": 0, "f_trouve": 0, "u_trouve": 0, "f_ok": 0, "u_ok": 0}
for cle, d in decisions.items():
    ep, mid, titre = cle.split("|", 2)
    t_h = float(mid) if mid != "oubli" else float(titre)
    titres_h = [titre if mid != "oubli" else d.get("titre_fr") or "", d.get("titre_fr") or ""]
    ef, eu = meilleur(titres_h, t_h, fusion[ep]), meilleur(titres_h, t_h, unique[ep])
    for e, s in ((ef, utilises_f), (eu, utilises_u)):
        if e:
            s.add((ep, e["t"], e["titre"]))
    ecarte = d["action"] == "ecarter"
    stats["cas"] += 1
    verdict = []
    for nom, e in (("3 passes", ef), ("unique", eu)):
        if ecarte:
            verdict.append(f"{nom} : " + ("le retient (tu l'as écarté)" if e else "d'accord, ne le retient pas"))
        elif not e:
            verdict.append(f"{nom} : MANQUÉ")
        else:
            ec = ecarts(d, e)
            verdict.append(f"{nom} : " + ("identique" if not ec else "; ".join(ec)))
    if not ecarte:
        stats["f_trouve"] += bool(ef); stats["u_trouve"] += bool(eu)
        stats["f_ok"] += bool(ef) and not ecarts(d, ef); stats["u_ok"] += bool(eu) and not ecarts(d, eu)
    moi = ("<b>Écarté</b> (pas une reco)" if ecarte else
           f"<b>{html.escape(d.get('titre_fr') or '')}</b> ({d['action']})<br>{html.escape(' · '.join(str(x) for x in [d.get('createur'), d.get('annee'), d.get('kind'), d.get('avis')] if x))}")
    lignes.append((cle, ep, moi, fiche(ef), fiche(eu), verdict))

# entrées de Haiku sans équivalent dans tes décisions
nouveaux = []
for ep in EPS:
    for e in fusion[ep]:
        if (ep, e["t"], e["titre"]) not in utilises_f:
            nouveaux.append((f"nouveau|{ep}|{e['t']}|{e['titre']}", ep, e))


def radios(cle, choix):
    return "".join(f'<label><input type="radio" name="{html.escape(cle, True)}" value="{v}"> {t}</label> ' for v, t in choix)


corps = []
for cle, ep, moi, f, u, v in lignes:
    corps.append(f"<tr><td>{ep}<br><small>{html.escape(cle.split('|', 1)[1])}</small></td><td>{moi}</td><td>{f}</td><td>{u}</td>"
                 f"<td class=v>{'<br>'.join(html.escape(x) for x in v)}</td>"
                 f"<td>{radios(cle, [('moi', 'Toi'), ('haiku', 'Haiku'), ('deux', 'Les deux'), ('aucun', 'Aucun')])}<br><input data-note='{html.escape(cle, True)}' placeholder='note'></td></tr>")
nl = []
for cle, ep, e in nouveaux:
    nl.append(f"<tr><td>{ep}</td><td colspan=3>{fiche(e)}</td><td></td>"
              f"<td>{radios(cle, [('reco', 'Vraie reco'), ('pas', 'Pas une reco'), ('doublon', 'Doublon')])}<br><input data-note='{html.escape(cle, True)}' placeholder='note'></td></tr>")

page = f"""<!doctype html><meta charset=utf-8><title>Comparaison v2 Haiku / décisions manuelles</title>
<style>body{{font:14px Inter,system-ui,sans-serif;margin:20px}}table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #888;padding:6px;vertical-align:top}}
th{{background:#FFD23F;position:sticky;top:0}}.v{{color:#B3125B;font-size:13px}}q{{color:#555}}input[data-note]{{width:95%}}tr.fait{{background:#e8f6ee}}</style>
<h1>v2 Haiku contre tes décisions manuelles</h1>
<p>{stats['cas']} cas décidés à la main. Parmi ceux que tu as validés/corrigés : <b>3 passes fusionnées</b> trouve {stats['f_trouve']} et en a {stats['f_ok']} sans écart ;
<b>passe unique</b> en trouve {stats['u_trouve']} et en a {stats['u_ok']} sans écart. Tes décisions ne sont pas supposées justes : tranche chaque ligne.
Les choix sont gardés dans ce navigateur. <button onclick="exporter()">Exporter mes choix (JSON)</button> <span id=cpt></span></p>
<table><tr><th>Épisode / cas</th><th>Ta décision</th><th>Haiku — 3 passes fusionnées</th><th>Haiku — passe unique</th><th>Écarts automatiques</th><th>Qui a raison ?</th></tr>
{''.join(corps)}
<tr><th colspan=6>Trouvé par Haiku (3 passes) mais absent de tes décisions : {len(nouveaux)} entrées à juger</th></tr>
{''.join(nl)}</table>
<script>
const K='cmp_v2'; let S=JSON.parse(localStorage.getItem(K)||'{{}}');
document.querySelectorAll('input[type=radio]').forEach(r=>{{ if(S[r.name]&&S[r.name].choix===r.value) r.checked=true;
 r.onchange=()=>{{S[r.name]=Object.assign(S[r.name]||{{}},{{choix:r.value}});sauver()}}}});
document.querySelectorAll('input[data-note]').forEach(i=>{{ i.value=(S[i.dataset.note]||{{}}).note||'';
 i.oninput=()=>{{S[i.dataset.note]=Object.assign(S[i.dataset.note]||{{}},{{note:i.value}});sauver()}}}});
function sauver(){{localStorage.setItem(K,JSON.stringify(S));compter()}}
function compter(){{document.getElementById('cpt').textContent=Object.values(S).filter(x=>x.choix).length+' tranchés'}}
function exporter(){{const a=document.createElement('a');a.href='data:application/json,'+encodeURIComponent(JSON.stringify(S,null,1));a.download='comparaison_choix.json';a.click()}}
compter();
</script>"""
(DOSSIER / "comparaison.html").write_text(page, encoding="utf-8")
json.dump({"stats": stats, "nouveaux": len(nouveaux)}, open(DOSSIER / "data/comparaison_stats.json", "w"), indent=1)
print(stats, "| nouveaux :", len(nouveaux))
for cle, ep, moi, f, u, v in lignes:
    print(cle[:50].ljust(50), " || ".join(v)[:150])
