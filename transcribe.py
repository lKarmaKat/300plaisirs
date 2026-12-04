"""Étape 2 — Transcription avec faster-whisper large-v3 (GPU).

Usage :
  python transcribe.py 0050 0090          # épisodes donnés (id du manifeste)
  python transcribe.py --pilotes          # les pilotes de config.yaml
  python transcribe.py --all              # tous les mini-zodes téléchargés
  python transcribe.py 0050 --clip 0,120  # extrait (sortie à part : NNNN_clip.json)
  --force : refait même si la sortie existe
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import yaml


def ajouter_dll_cuda():
    """Les DLL CUDA viennent des wheels pip nvidia-* : il faut déclarer leurs dossiers bin (Windows)."""
    import nvidia
    for base in nvidia.__path__:
        for bin_dir in Path(base).glob("*/bin"):
            os.add_dll_directory(str(bin_dir))
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ["PATH"]


def construire_prompt(cfg) -> str:
    noms = ", ".join(i["nom"] for i in cfg["intervenants"])
    alias = ", ".join(a for i in cfg["intervenants"] for a in i["alias"])
    return (f"300% Plaisir, le podcast de recommandations culturelles. Avec {noms} ({alias}). "
            "On parle de films, séries, BD, livres, jeux vidéo, musique.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--pilotes", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--clip")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
    data = Path(cfg["ingest"]["data_dir"])
    eps = json.loads((data / "episodes.json").read_text(encoding="utf-8"))
    mini = [e for e in eps if e["type"] == "minizode"]
    if args.all:
        ids = [e["id"] for e in mini]
    elif args.pilotes:
        ids = [e["id"] for e in mini if e["bonus_num"] in set(cfg["pilotes"])]
    else:
        ids = args.ids
    if not ids:
        sys.exit("Aucun épisode demandé.")

    (data / "transcripts").mkdir(exist_ok=True)
    ajouter_dll_cuda()
    from faster_whisper import BatchedInferencePipeline, WhisperModel

    modele = WhisperModel("large-v3", device="cuda", compute_type="float16")
    pipe = BatchedInferencePipeline(model=modele)
    prompt = construire_prompt(cfg)

    for i in ids:
        suffixe = "_clip" if args.clip else ""
        sortie = data / "transcripts" / f"{i}{suffixe}.json"
        audio = data / "audio" / f"{i}.mp3"
        if sortie.exists() and not args.force:
            print(f"{i} : déjà fait")
            continue
        if not (data / "audio" / f"{i}.ok").exists():
            print(f"{i} : audio absent ou incomplet, ignoré")
            continue
        kw = {}
        if args.clip:
            d, f = (float(x) for x in args.clip.split(","))
            kw["clip_timestamps"] = [{"start": d, "end": f}]
        t0 = time.time()
        segs, info = pipe.transcribe(
            str(audio), language="fr", beam_size=5, batch_size=16, vad_filter=True,
            word_timestamps=True, initial_prompt=prompt, **kw)
        segments = [{
            "start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
            "words": [{"w": w.word, "start": round(w.start, 2), "end": round(w.end, 2),
                       "p": round(w.probability, 3)} for w in (s.words or [])],
        } for s in segs]
        duree = time.time() - t0
        sortie.write_text(json.dumps({
            "episode": i, "model": "large-v3", "prompt": prompt, "segments": segments,
            "timing": {"audio_s": round(info.duration, 1), "calcul_s": round(duree, 1)},
        }, ensure_ascii=False), encoding="utf-8")
        print(f"{i} : {len(segments)} segments, {info.duration:.0f}s d'audio en {duree:.0f}s")


if __name__ == "__main__":
    main()
