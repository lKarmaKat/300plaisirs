"""Export / restauration des données non commitées (data/ : audio, transcriptions, extractions, décisions de relecture...).

But : ne jamais avoir à retélécharger ni à retraiter (transcription, voix, LLM) après un changement de machine ou un accident.
Chaque export crée un NOUVEAU fichier daté dans dist/ (jamais d'écrasement d'un export existant).
Les secrets (.env) ne sont JAMAIS inclus : à recopier à la main.

Usage :
  python exporter.py --plan                 # affiche ce qui serait exporté (taille), sans rien écrire
  python exporter.py                        # export complet -> dist/300plaisir_data_AAAAMMJJ-HHMMSS.zip
  python exporter.py --sans-audio           # export léger (tout sauf data/audio), en quelques secondes
  python exporter.py --seulement-audio      # uniquement l'audio (à faire rarement : il ne change pas)
  python exporter.py --restaurer dist/xxx.zip [--force]   # remet les fichiers dans data/ (n'écrase rien sans --force)
"""
import argparse, json, sys, time, zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
DATA = Path("data")
DIST = Path("dist")
SANS_COMPRESSION = {".mp3", ".wav", ".zip", ".ckpt", ".npz"}  # déjà compacts ou peu compressibles
EXCLUS = {"__pycache__"}


def fichiers(mode: str) -> list[Path]:
    out = []
    for p in sorted(DATA.rglob("*")):
        if not p.is_file() or p.suffix == ".tmp" or EXCLUS & set(p.parts):
            continue
        audio = p.relative_to(DATA).parts[0] == "audio"
        if (mode == "sans-audio" and audio) or (mode == "audio" and not audio):
            continue
        out.append(p)
    return out


def taille(octets: float) -> str:
    return f"{octets / 1e6:,.0f} Mo".replace(",", " ")


def exporter(mode: str, plan: bool) -> None:
    liste = fichiers(mode)
    total = sum(p.stat().st_size for p in liste)
    print(f"{len(liste)} fichiers, {taille(total)} à exporter (mode : {mode}).")
    if plan:
        for d in sorted({p.relative_to(DATA).parts[0] for p in liste}):
            n = [p for p in liste if p.relative_to(DATA).parts[0] == d]
            print(f"  {d:28} {len(n):5} fichiers  {taille(sum(p.stat().st_size for p in n))}")
        return
    DIST.mkdir(exist_ok=True)
    nom = f"300plaisir_data_{time.strftime('%Y%m%d-%H%M%S')}" + {"complet": "", "sans-audio": "_sans-audio", "audio": "_audio"}[mode] + ".zip"
    cible = DIST / nom
    n = 2
    while cible.exists():  # ne jamais écraser un export existant
        cible = DIST / nom.replace(".zip", f"_{n}.zip")
        n += 1
    part = cible.with_suffix(".zip.part")
    t0 = time.time()
    with zipfile.ZipFile(part, "w", allowZip64=True) as z:
        manifeste = {"cree": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": mode, "fichiers": len(liste), "octets": total}
        z.writestr("MANIFEST.json", json.dumps(manifeste, ensure_ascii=False, indent=1))
        for i, p in enumerate(liste, 1):
            comp = zipfile.ZIP_STORED if p.suffix in SANS_COMPRESSION else zipfile.ZIP_DEFLATED
            z.write(p, p.relative_to(DATA).as_posix(), compress_type=comp)
            if i % 200 == 0:
                print(f"  {i}/{len(liste)}...")
    part.replace(cible)
    print(f"OK : {cible} ({taille(cible.stat().st_size)}) en {time.time() - t0:.0f} s.")


def restaurer(archive: Path, force: bool) -> None:
    racine = DATA.resolve()
    ecrits = sautes = 0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.filename == "MANIFEST.json" or info.is_dir():
                continue
            dest = (DATA / info.filename).resolve()
            if racine not in dest.parents:  # protection : jamais en dehors de data/
                print(f"  IGNORÉ (chemin suspect) : {info.filename}")
                continue
            if dest.exists() and not force:
                sautes += 1
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(dest, "wb") as out:
                while bloc := src.read(1 << 20):
                    out.write(bloc)
            ecrits += 1
    print(f"Restauré : {ecrits} fichiers écrits, {sautes} déjà présents (utilise --force pour les écraser).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--sans-audio", action="store_true")
    ap.add_argument("--seulement-audio", action="store_true")
    ap.add_argument("--restaurer", type=Path)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.restaurer:
        restaurer(a.restaurer, a.force)
    else:
        exporter("sans-audio" if a.sans_audio else "audio" if a.seulement_audio else "complet", a.plan)


main()
