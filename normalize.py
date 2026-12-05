"""Étape 6 — Normalisation des titres : corrige les titres déformés par Whisper à l'aide de bases de référence.

Cascade : alias manuel (aliases.yaml) > recherche API > similarité (rapidfuzz) > inconnu + suggestions.
Sources : TMDB (film, série ; jeton dans .env), MusicBrainz (musique), Open Library (livre),
Wikidata (jeu vidéo, BD). Podcast, spectacle, produit, autre : pas de source fiable -> non traités.
Les réponses sont mises en cache (data/cache/) : idempotent et reprenable.

Usage : python normalize.py [ids...]   (par défaut : tous les épisodes validés)
"""
import json, os, re, sys, time, unicodedata
from pathlib import Path
import requests, yaml
from rapidfuzz import fuzz
from env import charger_env
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
charger_env()
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
NZ = cfg["normalize"]
DATA = Path(cfg["ingest"]["data_dir"])
CACHE = DATA / "cache"
CACHE.mkdir(exist_ok=True)
UA = {"User-Agent": NZ["user_agent"]}
ALIAS = (yaml.safe_load(Path("aliases.yaml").read_text(encoding="utf-8")) or {}).get("alias", {})


def cle(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"\b(the|le|la|les|l|un|une|des|de|du|d)\b", " ", s.replace("'", " "))
    return " ".join(re.sub(r"[^\w ]", " ", s).split())


def score(brut: str, cand: str) -> float:
    a, b = cle(brut), cle(cand)
    if not a or not b:
        return 0.0
    sc = max(fuzz.ratio(a, b), 0.9 * fuzz.partial_ratio(a, b) if min(len(a), len(b)) >= 6 else 0)
    if set(re.findall(r"\d+", a)) != set(re.findall(r"\d+", b)):
        sc -= 25  # garde-fou sur les numéros (« 2 » ≠ « 3 »)
    return round(sc, 1)


def cached_get(nom: str, url: str, params=None, headers=None, pause=0.0):
    f = CACHE / (re.sub(r"[^a-zA-Z0-9]", "_", nom)[:150] + ".json")
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    for essai in range(5):
        time.sleep(pause + 4 * essai)
        r = requests.get(url, params=params, headers={**UA, **(headers or {})}, timeout=30)
        if r.status_code in (429, 502, 503, 504):
            continue
        break
    r.raise_for_status()
    data = r.json()
    ecrire_json(f, data)
    return data


# --- sources : chacune renvoie une liste de candidats {titre, autres, annee, source, ref, extra} ---
def src_tmdb(q):
    tok = os.environ.get("TMDB_TOKEN")
    if not tok:
        return []
    out = []
    for lang in ("fr-FR", "en-US"):
        d = cached_get(f"tmdb_{lang}_{cle(q)}", "https://api.themoviedb.org/3/search/multi",
                       {"query": q, "language": lang, "include_adult": "false"}, {"Authorization": f"Bearer {tok}"})
        for x in d.get("results", [])[:6]:
            if x.get("media_type") in ("movie", "tv"):
                out.append({"titre": x.get("title") or x.get("name"), "autres": [x.get("original_title") or x.get("original_name")],
                            "annee": (x.get("release_date") or x.get("first_air_date") or "")[:4], "source": "tmdb",
                            "ref": f"{x['media_type']}/{x['id']}", "pop": x.get("popularity", 0),
                            "extra": x["media_type"]})
    return out


def src_musicbrainz(q):
    out = []
    for ent, champ in (("recording", "recording"), ("release-group", "release-group"), ("artist", "artist")):
        d = cached_get(f"mb_{ent}_{cle(q)}", f"https://musicbrainz.org/ws/2/{ent}", {"query": q, "fmt": "json", "limit": 5},
                       pause=NZ["pause_musicbrainz_s"])
        for x in d.get(ent + "s", d.get(ent.replace("-", "_") + "s", []))[:5]:
            nom = x.get("title") or x.get("name")
            art = ", ".join(a["name"] for a in x.get("artist-credit", []) if isinstance(a, dict) and "name" in a)
            out.append({"titre": nom, "autres": [], "annee": (x.get("first-release-date") or x.get("life-span", {}).get("begin") or "")[:4],
                        "source": "musicbrainz", "ref": f"{ent}/{x['id']}", "pop": x.get("score", 0),
                        "extra": f"{ent}" + (f" de {art}" if art else "")})
    return out


def src_openlibrary(q):
    d = cached_get(f"ol_{cle(q)}", "https://openlibrary.org/search.json", {"q": q, "limit": 6, "fields": "key,title,author_name,first_publish_year"})
    return [{"titre": x["title"], "autres": [], "annee": str(x.get("first_publish_year", "")), "source": "openlibrary",
             "ref": x["key"], "pop": 0, "extra": ", ".join(x.get("author_name", [])[:2])} for x in d.get("docs", [])]


def src_wikidata(q, motifs):
    out = []
    for lang in ("fr", "en"):
        d = cached_get(f"wd_{lang}_{cle(q)}", "https://www.wikidata.org/w/api.php",
                       {"action": "wbsearchentities", "search": q, "language": lang, "type": "item", "limit": 8, "format": "json"})
        for x in d.get("search", []):
            desc = (x.get("description") or "").lower()
            if any(m in desc for m in motifs):
                out.append({"titre": x["label"], "autres": [x.get("match", {}).get("text", "")], "annee": "", "source": "wikidata",
                            "ref": x["id"], "pop": 0, "extra": x.get("description", "")})
    return out


KIND_SOURCES = {
    "film": [src_tmdb], "serie": [src_tmdb], "musique": [src_musicbrainz], "livre": [src_openlibrary],
    "jeu_video": [lambda q: src_wikidata(q, ["jeu vid", "video game"])],
    "bd": [lambda q: src_wikidata(q, ["bande dessin", "comic", "manga", "webcomic", "série de bande"]), src_openlibrary],
}

# --- artiste cité dans le texte + recherche MusicBrainz qualifiée par l'artiste ---
_NOM = r"[A-ZÉÈÀÂÊÎÔÛ0-9][\w'’\-]*(?:\s+(?:[A-ZÉÈÀÂÊÎÔÛ0-9&][\w'’\-]*|de|la|le|the|and|&|of|du)){0,3}"


def createur_dans_texte(ep: str, t: float, titre: str) -> str:
    """Cherche « <titre> de/d'/par/du <Nom> » dans la transcription autour de l'instant t. Renvoie '' si rien."""
    f = DATA / "transcripts" / f"{ep}.json"
    if not f.exists() or t is None:
        return ""
    tr = json.loads(f.read_text(encoding="utf-8"))
    texte = " ".join(s["text"] for s in tr["segments"] if t - 30 <= s["start"] <= t + 60)
    m = re.search(re.escape(titre.strip()) + r"[\s,]+(?i:de|d['’]|par|du|des|of)\s*(" + _NOM + ")", texte)
    return m.group(1).strip(" .,") if m else ""


def musique_par_artiste(titre: str, artiste: str):
    """Résout un morceau en le qualifiant par l'artiste : MusicBrainz recording + artist. None si pas de résultat net."""
    d = cached_get(f"mbqa_{cle(titre)}_{cle(artiste)}", "https://musicbrainz.org/ws/2/recording",
                   {"query": f'recording:"{titre}" AND artist:"{artiste}"', "fmt": "json", "limit": 15},
                   pause=NZ["pause_musicbrainz_s"])
    bons = []
    for x in d.get("recordings", []):
        art = ", ".join(a["name"] for a in x.get("artist-credit", []) if isinstance(a, dict) and "name" in a)
        st, sa = score(titre, x.get("title", "")), score(artiste, art)
        sa = max(sa, 90.0 if cle(artiste) and cle(artiste) in cle(art) else 0)
        if st >= NZ["seuil_resolu"] and sa >= 80:
            bons.append((x.get("first-release-date") or "9999", x, art, st))
    if not bons:
        return None
    bons.sort(key=lambda b: b[0])  # la plus ancienne = enregistrement d'origine
    date, x, art, st = bons[0]
    return {"statut": "resolu", "score": st, "title_clean": x["title"], "annee": date[:4] if date != "9999" else "",
            "source": "musicbrainz", "ref": f"recording/{x['id']}", "detail": f"recording de {art}", "artiste": art,
            "suggestions": [], "depart_par": f"artiste « {artiste} »"}


def annees_dans_texte(ep: str, t: float) -> list[dict]:
    """Années (1950-2029) et décennies (« années 80 ») dites autour de l'instant t, avec la phrase d'origine."""
    f = DATA / "transcripts" / f"{ep}.json"
    if not f.exists() or t is None:
        return []
    tr = json.loads(f.read_text(encoding="utf-8"))
    texte = " ".join(s["text"] for s in tr["segments"] if t - 40 <= s["start"] <= t + 110)
    out, vus = [], set()
    for m in re.finditer(r"\b(19[5-9]\d|20[0-2]\d)\b|années?\s+(?:19)?([2-9]0)\b", texte, re.I):
        val = m.group(1) or ("années " + m.group(2))
        if val in vus:
            continue
        vus.add(val)
        a, b = max(0, m.start() - 70), min(len(texte), m.end() + 70)
        out.append({"annee": val, "extrait": ("…" if a else "") + texte[a:b].strip() + ("…" if b < len(texte) else "")})
    return out[:6]


def normaliser(r: dict) -> dict:
    brut = r["title_raw"].strip()
    base = {"title_raw": brut, "kind": r["kind"]}
    a = ALIAS.get(brut.lower()) or next((v for k, v in ALIAS.items() if cle(k) == cle(brut)), None)
    if a:
        if a.get("exclure"):
            return {**base, "statut": "exclu_manuel"}
        return {**base, "statut": "alias_manuel", "title_clean": a["canonique"], "score": 100}
    sources = KIND_SOURCES.get(r["kind"])
    if not sources:
        return {**base, "statut": "non_applicable"}
    if r["kind"] == "musique":
        artiste = (r.get("precision") or {}).get("creator_raw") or r.get("creator_raw") or createur_dans_texte(r.get("episode", ""), r.get("t_titre") or r.get("t_start"), brut)
        if artiste:
            try:
                res = musique_par_artiste(brut, artiste)
            except Exception:
                res = None
            if res:
                return {**base, **res, "artiste_dit": artiste}
            base["artiste_dit"] = artiste  # artiste connu mais morceau non retrouvé : on garde l'info pour la relecture
    def chercher(q):
        cands = []
        for s in sources:
            cands += s(q)
        out = []
        for c in cands:
            sc = max([score(brut, c["titre"])] + [score(brut, x) for x in c["autres"] if x])
            out.append((sc, c.get("pop", 0), c))
        return out
    try:
        scored = chercher(brut)
        if not scored or max(t[0] for t in scored) < NZ["seuil_resolu"]:
            # repli : titres déformés -> on cherche avec des morceaux (sans 1er mot, 2-3 derniers mots)
            mots = brut.split()
            variantes = {" ".join(mots[1:]), " ".join(mots[-3:]), " ".join(mots[-2:]), " ".join(mots[:2])}
            for v in variantes:
                if len(v.split()) >= 2 and v != brut:
                    scored += chercher(v)
    except Exception as e:
        return {**base, "statut": "erreur_source", "erreur": str(e)[:120]}
    scored.sort(key=lambda t: (-t[0], -t[1]))
    vus, sugg = set(), []
    for sc_, _, c_ in scored:
        if c_["ref"] not in vus and len(sugg) < 4:
            vus.add(c_["ref"]); sugg.append({"titre": c_["titre"], "annee": c_["annee"], "extra": c_["extra"], "source": c_["source"], "score": sc_})
    if not scored:
        return {**base, "statut": "inconnu", "suggestions": []}
    sc, _, c = scored[0]
    st = "resolu" if sc >= NZ["seuil_resolu"] else "probable" if sc >= NZ["seuil_probable"] else "inconnu"
    refs_top = {t[2]["ref"] for t in scored if t[0] >= max(sc - 1, NZ["seuil_resolu"]) and cle(t[2]["titre"]) == cle(c["titre"])}
    annees = {t[2]["annee"] for t in scored if t[2]["ref"] in refs_top and t[2]["annee"]}
    if st == "resolu" and len(refs_top) > 1 and len(annees) > 1:
        st = "ambigu"  # plusieurs œuvres portent ce titre : on ne choisit pas seul
        # tentative de départage par le créateur cité (TMDB : distribution et équipe)
        createur = ((r.get("precision") or {}).get("creator_raw") or r.get("creator_raw") or "")
        tok = os.environ.get("TMDB_TOKEN")
        if createur and tok:
            gagnants = []
            for t in scored:
                c_ = t[2]
                if c_["ref"] in refs_top and c_["source"] == "tmdb":
                    try:
                        cr = cached_get("tmdbcr_" + c_["ref"].replace("/", "_"), f"https://api.themoviedb.org/3/{c_['ref']}/credits",
                                        {"language": "fr-FR"}, {"Authorization": f"Bearer {tok}"})
                    except Exception:
                        continue
                    noms = {cle(p["name"]) for p in cr.get("cast", [])[:15] + cr.get("crew", [])}
                    if cle(createur) in noms:
                        gagnants.append(t)
            if len(gagnants) == 1:
                sc, _, c = gagnants[0]
                st = "resolu"
                out_extra = {"depart_par": f"créateur « {createur} »"}
    out = {**base, "statut": st, "score": sc, "suggestions": sugg, **(locals().get("out_extra") or {})}
    if st != "inconnu":
        out.update({"title_clean": c["titre"], "annee": c["annee"], "source": c["source"], "ref": c["ref"], "detail": c["extra"]})
    return out


def main():
    ids = sys.argv[1:] or [p.stem for p in sorted((DATA / "validation").glob("0*.json"))]
    (DATA / "normalized").mkdir(exist_ok=True)
    stats, queue = {}, {}
    for ep in ids:
        v = json.loads((DATA / "validation" / f"{ep}.json").read_text(encoding="utf-8"))
        res = []
        for r in v["recommandations"]:
            n = normaliser(r)
            if r["kind"] == "musique":
                n["annees_texte"] = annees_dans_texte(ep, r.get("t_titre") or r["t_start"])
            res.append({**n, "t_start": r["t_start"], "recommandeur": r.get("recommandeur"), "confiance": r["confiance"]})
            stats[n["statut"]] = stats.get(n["statut"], 0) + 1
            if n["statut"] in ("probable", "inconnu", "erreur_source", "ambigu"):
                queue.setdefault(ep, []).append({k: n.get(k) for k in ("title_raw", "kind", "statut", "score", "suggestions", "erreur")})
        ecrire_json(DATA / "normalized" / f"{ep}.json", {"episode": ep, "recommandations": res}, indent=1)
        print(ep, {s: sum(1 for x in res if x["statut"] == s) for s in sorted({x["statut"] for x in res})})
    ecrire_json(DATA / "normalized" / "review_queue.json", queue, indent=1)
    print("TOTAL", stats)


if __name__ == "__main__":
    main()
