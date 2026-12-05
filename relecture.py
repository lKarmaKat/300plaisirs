"""Outil de relecture local (privé) : écouter l'extrait, valider / écarter / corriger.

Lance un petit serveur sur 127.0.0.1 (jamais exposé au réseau) :
  python relecture.py            -> http://127.0.0.1:8765
Les décisions sont enregistrées dans data/relecture/decisions.json (écriture atomique,
reprenable : on peut fermer et rouvrir sans rien perdre). L'audio vient de data/audio/
et l'extrait joué va de t_titre - 10 s à t_titre + 20 s (pas de décalage de pubs :
c'est le fichier même qui a été transcrit).
"""
import argparse
import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from utils import ecrire_json

DATA = Path("data")
DECISIONS = DATA / "relecture" / "decisions.json"
SEUIL_SUR = 0.8


def charger_cas() -> list[dict]:
    """Construit la liste des cas à relire à partir de la validation et de la normalisation."""
    cas = []
    verdicts = lire_verdicts()
    eps = {e["id"]: e for e in json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))}
    for f in sorted((DATA / "validation").glob("0*.json")):
        val = json.loads(f.read_text(encoding="utf-8"))
        ep = val["episode"]
        e = eps.get(ep, {})
        titre_ep = re.sub(r"^300% ", "", e.get("titre", ""))
        date_ep = e.get("date", "")
        nf = DATA / "normalized" / f.name
        norm = {}
        if nf.exists():
            for r in json.loads(nf.read_text(encoding="utf-8"))["recommandations"]:
                norm[(r["title_raw"], r["t_start"])] = r
        for r in val["recommandations"]:
            n = norm.get((r["title_raw"], r["t_start"]), {})
            statut = n.get("statut", "non_applicable")
            avis = (r.get("precision") or {}).get("avis") or r.get("avis")
            motifs = []
            if r["confiance"] < SEUIL_SUR:
                motifs.append("A relire")
            if statut in ("probable", "ambigu", "inconnu"):
                motifs.append("Titre douteux")
            if avis in ("negatif", "mitige"):
                motifs.append("Avis negatif")
            if str(n.get("depart_par", "")).startswith(("artiste", "créateur")):
                motifs.append("Depage par le createur")
            if statut == "non_applicable" and r["kind"] in ("spectacle", "produit", "autre", "podcast"):
                motifs.append("Sans source")
            if not motifs:
                continue
            cas.append({
                "id": f"{ep}|{r['t_start']}|{r['title_raw']}", "type": "reco", "episode": ep, "titre_ep": titre_ep, "date_ep": date_ep,
                "motifs": motifs, "brut": r["title_raw"], "kind": r["kind"], "avis": avis,
                "quote": r.get("quote", ""), "why": r.get("why", ""), "qui": r.get("recommandeur") or r.get("speaker_hint"),
                "createur": r.get("creator_raw") or n.get("artiste_dit"), "annee_dite": r.get("year"),
                "t": r.get("t_titre") if r.get("t_titre") is not None else r["t_start"],
                "confiance": r["confiance"], "drapeaux": r.get("drapeaux", []),
                "statut": statut, "propose": n.get("title_clean"), "propose_annee": n.get("annee"), "propose_detail": n.get("detail"), "annees_texte": n.get("annees_texte", []), "depart_par": n.get("depart_par"),
                "suggestions": n.get("suggestions", [])[:6],
                "agent": verdicts.get(f"{ep}|{r['t_start']}|{r['title_raw']}"),
            })
        for o in val.get("oublis_probables", []):
            t = o.get("t") or o.get("t_start") or 0
            cas.append({
                "id": f"{ep}|oubli|{t}", "type": "oubli", "episode": ep, "titre_ep": titre_ep, "date_ep": date_ep, "motifs": ["Oubli probable"],
                "brut": "(titre à retrouver)", "kind": "autre", "avis": None, "quote": o.get("texte") or "",
                "why": "", "qui": o.get("recommandeur") or o.get("speaker"), "createur": None, "annee_dite": None,
                "t": t, "confiance": 0, "drapeaux": [], "statut": "oubli", "propose": None, "propose_annee": None,
                "suggestions": [],
            })
    return cas


def lire_verdicts() -> dict:
    """Verdicts des agents de pré-relecture (data/pretraitement/verdicts_agent.json), indexés par id de cas."""
    f = DATA / "pretraitement" / "verdicts_agent.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def lire_decisions() -> dict:
    if DECISIONS.exists():
        return json.loads(DECISIONS.read_text(encoding="utf-8"))
    return {}


class Gestionnaire(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silence
        pass

    def _json(self, obj, code=200):
        corps = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path == "/":
            page = (Path(__file__).parent / "relecture.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
        elif self.path == "/api/cas":
            self._json({"cas": charger_cas(), "decisions": lire_decisions()})
        else:
            m = re.fullmatch(r"/audio/(\d{4})\.mp3", self.path)
            if m and (DATA / "audio" / f"{m.group(1)}.mp3").exists():
                self._audio(DATA / "audio" / f"{m.group(1)}.mp3")
            else:
                self.send_error(404)

    def _audio(self, chemin: Path):
        """Sert le MP3 avec prise en charge de Range (nécessaire pour se placer dans le fichier)."""
        taille = chemin.stat().st_size
        debut, fin = 0, taille - 1
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        code = 200
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                debut = int(m.group(1))
                if m.group(2):
                    fin = min(int(m.group(2)), taille - 1)
            else:
                debut = max(0, taille - int(m.group(2)))
            code = 206
        if debut > fin or debut >= taille:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{taille}")
            self.end_headers()
            return
        self.send_response(code)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fin - debut + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
        self.end_headers()
        try:
            with open(chemin, "rb") as f:
                f.seek(debut)
                reste = fin - debut + 1
                while reste > 0:
                    bloc = f.read(min(65536, reste))
                    if not bloc:
                        break
                    self.wfile.write(bloc)
                    reste -= len(bloc)
        except (ConnectionError, OSError):
            pass  # le navigateur a interrompu la lecture : normal

    def do_POST(self):
        if self.path != "/api/decision":
            return self.send_error(404)
        n = int(self.headers.get("Content-Length", 0))
        d = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(d.get("id"), str) or d.get("action") not in ("valider", "ecarter", "corriger", "annuler"):
            return self._json({"erreur": "requête invalide"}, 400)
        tout = lire_decisions()
        if d["action"] == "annuler":
            tout.pop(d["id"], None)
        else:
            tout[d["id"]] = {k: d.get(k) for k in ("action", "titre_fr", "titre_original", "createur", "annee", "kind", "avis", "note", "ref")}
            tout[d["id"]]["date"] = time.strftime("%Y-%m-%d %H:%M:%S")
        DECISIONS.parent.mkdir(parents=True, exist_ok=True)
        ecrire_json(DECISIONS, tout)
        self._json({"ok": True, "traitees": len(tout)})


def main():
    ap = argparse.ArgumentParser(description="Outil de relecture local (écoute des extraits, validation).")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Gestionnaire)
    print(f"Outil de relecture : http://127.0.0.1:{a.port}  (Ctrl+C pour arrêter)")
    print(f"{len(charger_cas())} cas à relire ; décisions dans {DECISIONS}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt.")


if __name__ == "__main__":
    main()
