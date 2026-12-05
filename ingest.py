"""Étape 1 — Ingestion : lit le flux RSS, écrit le manifeste, télécharge les MP3.

Usage :
  python ingest.py                 # met à jour data/episodes.json et affiche le plan
  python ingest.py --download      # télécharge les pilotes (config.yaml : pilotes)
  python ingest.py --download --all     # télécharge tous les mini-zodes
  python ingest.py --download --force   # refait les téléchargements
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import feedparser
import requests
import yaml


def charger_config(chemin="config.yaml"):
    return yaml.safe_load(Path(chemin).read_text(encoding="utf-8"))


def duree_en_secondes(texte) -> int:
    """'16:11', '1:04:24' ou '971' -> secondes."""
    if not texte:
        return 0
    morceaux = [int(x) for x in str(texte).split(":")]
    total = 0
    for m in morceaux:
        total = total * 60 + m
    return total


def classer(titre: str, cfg: dict) -> tuple[str, int | None]:
    """Retourne (type, numéro de bonus) ; type in minizode | invite | long | autre."""
    mz = cfg["minizode"]
    if any(re.search(p, titre) for p in mz["exclus"]):
        return "autre", None
    m = re.search(mz["titre_bonus"], titre)
    if m:
        return "minizode", int(m.group(1))
    if re.search(mz["titre_invite"], titre):
        return "invite", None  # bonus avec invité : extraits d'autres émissions, hors périmètre
    if re.match(r"\d+\s*-", titre):
        return "long", None
    return "autre", None


def construire_manifeste(cfg: dict) -> list[dict]:
    flux = feedparser.parse(cfg["feed_url"], agent=cfg["ingest"]["user_agent"])
    if not flux.entries:
        sys.exit("Flux vide ou illisible.")
    eps = []
    for e in flux.entries:
        titre = e.title.strip()
        type_, num = classer(titre, cfg)
        mp3 = next((l.href for l in e.get("enclosures", []) if "audio" in l.get("type", "audio")), None)
        eps.append({
            "guid": e.id,
            "titre": titre,
            "date": time.strftime("%Y-%m-%d", e.published_parsed),
            "duree_s": duree_en_secondes(e.get("itunes_duration")),
            "mp3_url": mp3,
            "description": e.get("summary", ""),
            "type": type_,
            "bonus_num": num,
        })
    # Rang chronologique : clé unique et stable (le numéro de bonus a des doublons)
    eps.sort(key=lambda x: x["date"])
    for i, ep in enumerate(eps, 1):
        ep["id"] = f"{i:04d}"
    return eps


def telecharger(ep: dict, cfg: dict, dossier: Path, force: bool) -> str:
    """Télécharge un MP3 avec reprise (Range). Le HEAD d'Acast renvoie un Content-Length faux :
    on se fie uniquement au GET (Content-Length ou Content-Range)."""
    ing = cfg["ingest"]
    dest = dossier / f"{ep['id']}.mp3"
    marque = dest.with_suffix(".ok")  # présent = téléchargement vérifié complet
    if force:
        dest.unlink(missing_ok=True)
        marque.unlink(missing_ok=True)
    if marque.exists() and dest.exists():
        return "déjà fait"
    for essai in range(1, ing["essais"] + 1):
        try:
            debut = dest.stat().st_size if dest.exists() else 0
            h = {"User-Agent": ing["user_agent"]}
            if debut:
                h["Range"] = f"bytes={debut}-"
            with requests.get(ep["mp3_url"], headers=h, stream=True, timeout=ing["timeout_s"]) as r:
                if r.status_code == 416:  # déjà complet
                    marque.touch()
                    return "téléchargé"
                r.raise_for_status()
                if debut and r.status_code != 206:
                    debut = 0  # Range ignoré : on repart de zéro
                restant = int(r.headers.get("Content-Length", 0)) or None
                recu = 0
                with open(dest, "ab" if debut else "wb") as f:
                    for bloc in r.iter_content(1 << 16):
                        f.write(bloc)
                        recu += len(bloc)
            if restant is None or recu == restant:
                marque.touch()
                return "téléchargé"
            print(f"   essai {essai} : incomplet ({recu}/{restant})")
        except requests.RequestException as err:
            print(f"   essai {essai} : {err}")
        time.sleep(ing["pause_s"])
    return "ÉCHEC"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--download", action="store_true", help="télécharge les MP3")
    ap.add_argument("--all", action="store_true", help="tous les mini-zodes (sinon : pilotes)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    cfg = charger_config()
    data = Path(cfg["ingest"]["data_dir"])
    (data / "audio").mkdir(parents=True, exist_ok=True)

    eps = construire_manifeste(cfg)
    (data / "episodes.json").write_text(json.dumps(eps, ensure_ascii=False, indent=1), encoding="utf-8")
    mini = [e for e in eps if e["type"] == "minizode"]
    print(f"{len(eps)} épisodes ; {len(mini)} mini-zodes ; "
          f"{sum(e['type'] == 'long' for e in eps)} longs ; {sum(e['type'] == 'autre' for e in eps)} autres.")

    if not args.download:
        return
    pilotes = set(cfg["pilotes"])
    cibles = mini if args.all else [e for e in mini if e["bonus_num"] in pilotes]
    print(f"Téléchargement de {len(cibles)} fichier(s).")
    for ep in cibles:
        etat = telecharger(ep, cfg, data / "audio", args.force)
        print(f"{ep['id']} #{ep['bonus_num']} {ep['titre'][:50]} -> {etat}")
        if etat != "déjà fait":
            time.sleep(cfg["ingest"]["pause_s"])


if __name__ == "__main__":
    main()
