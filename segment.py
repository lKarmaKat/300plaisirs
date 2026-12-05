"""Étape 3 — Découpage d'un mini-zode par intervenant, à partir de la voix (ECAPA, CPU).

Constat sur les pilotes : il n'y a PAS de jingle de transition entre intervenants (chacun enregistre
seul, le montage est un collage sec). Seule l'intro (sketch) est commune. On classe donc des fenêtres de
3 s par similarité cosinus avec l'empreinte de chaque intervenant.

Usage :
  python segment.py --refs            # calcule les empreintes (data/refs/voix.npz) depuis config.yaml
  python segment.py 0050 0090         # découpe les épisodes donnés
  python segment.py --pilotes
  --force : refait
"""
import argparse, json, sys
from pathlib import Path
import numpy as np, yaml
from utils import ecrire_json

sys.stdout.reconfigure(encoding="utf-8")
cfg = yaml.safe_load(Path("config.yaml").read_text(encoding="utf-8"))
SEG = cfg["segment"]
DATA = Path(cfg["ingest"]["data_dir"])


def embeddings(ep: str) -> dict:
    """Empreintes par fenêtre (mises en cache dans data/emb/NNNN.npz)."""
    cache = DATA / "emb" / f"{ep}.npz"
    if cache.exists():
        return dict(np.load(cache))
    import librosa, torch
    from speechbrain.inference.speaker import EncoderClassifier
    clf = EncoderClassifier.from_hparams(source=str(DATA / "ecapa"), savedir=str(DATA / "ecapa"),
                                         run_opts={"device": "cpu"})
    sr = 16000
    y, _ = librosa.load(DATA / "audio" / f"{ep}.mp3", sr=sr)
    W, H = int(SEG["fenetre_s"] * sr), int(SEG["pas_s"] * sr)
    starts = list(range(0, len(y) - W, H))
    ems, rms = [], []
    for k in range(0, len(starts), 32):
        b = starts[k:k + 32]
        with torch.no_grad():
            ems.append(clf.encode_batch(torch.tensor(np.stack([y[s:s + W] for s in b]))).squeeze(1).numpy())
        rms += [float(np.sqrt((y[s:s + W] ** 2).mean())) for s in b]
    out = {"emb": np.concatenate(ems), "t": np.array(starts) / sr, "rms": np.array(rms)}
    cache.parent.mkdir(exist_ok=True)
    np.savez(cache, **out)
    return out


def unit(x):
    return x / np.linalg.norm(x, axis=-1, keepdims=True)


def construire_refs():
    profils = {}
    for nom, eps in SEG["refs_voix"].items():
        v = []
        for ep, (a, b) in eps.items():
            d = embeddings(ep)
            m = (d["t"] >= a) & (d["t"] + SEG["fenetre_s"] <= b) & (d["rms"] > 0.01)
            v.append(unit(d["emb"][m]))
        c = unit(np.concatenate(v).mean(0))
        profils[nom] = c
    noms = list(profils)
    (DATA / "refs").mkdir(exist_ok=True)
    np.savez(DATA / "refs" / "voix.npz", noms=noms, c=np.stack([profils[n] for n in noms]))
    print("Empreintes :", noms, "| similarités croisées :",
          {f"{a}/{b}": round(float(profils[a] @ profils[b]), 2) for i, a in enumerate(noms) for b in noms[i + 1:]})


def fin_intro(ep: str) -> float:
    """Fin du sketch d'intro : dernier mot « t'inquiète » dans les 75 premières secondes (sinon 50 s)."""
    try:
        tr = json.loads((DATA / "transcripts" / f"{ep}.json").read_text(encoding="utf-8"))["segments"]
    except FileNotFoundError:
        return 50.0
    fins = [w["end"] for s in tr if s["start"] < 75 for w in s["words"] if "inquiète" in w["w"].lower()]
    return max(fins) if fins else 50.0


def decouper(ep: str):
    d = embeddings(ep)
    ref = np.load(DATA / "refs" / "voix.npz")
    noms = list(ref["noms"]) + ["autre"]
    sim = unit(d["emb"]) @ ref["c"].T
    lab = sim.argmax(1)
    conf = sim.max(1)
    lab = np.where((conf < SEG["seuil_cos"]) | (d["rms"] < 0.01), len(noms) - 1, lab)
    intro = fin_intro(ep)
    lab = np.where(d["t"] < intro - 1.5, len(noms) - 1, lab)
    # lissage médian sur 5 fenêtres
    pad = np.pad(lab, 2, mode="edge")
    lab = np.array([np.bincount(pad[k:k + 5]).argmax() for k in range(len(lab))])
    # runs
    runs, st = [], 0
    for k in range(1, len(lab) + 1):
        if k == len(lab) or lab[k] != lab[st]:
            runs.append([st, k - 1, int(lab[st])])
            st = k
    # fusion des runs trop courts avec le plus long voisin
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for j, (a, b, l) in enumerate(runs):
            if (d["t"][b] + SEG["fenetre_s"] - d["t"][a]) < SEG["duree_min_s"]:
                voisins = [x for x in (j - 1, j + 1) if 0 <= x < len(runs)]
                v = max(voisins, key=lambda x: runs[x][1] - runs[x][0])
                runs[v][0], runs[v][1] = min(runs[v][0], a), max(runs[v][1], b)
                del runs[j]
                changed = True
                break
    # re-fusion des voisins de même label
    fus = [runs[0]]
    for r in runs[1:]:
        if r[2] == fus[-1][2]:
            fus[-1][1] = r[1]
        else:
            fus.append(r)
    out = []
    for n, (a, b, l) in enumerate(fus):
        m = slice(a, b + 1)
        out.append({"index": n, "t_start": round(float(d["t"][a]), 1),
                    "t_end": round(float(d["t"][b] + SEG["fenetre_s"]), 1),
                    "speaker": noms[l], "speaker_conf": round(float(conf[m].mean()), 2),
                    "method": "voix_ecapa"})
    return out, intro


def revue(segs, ep):
    """Motifs de mise en file de relecture (review_queue)."""
    parlants = [s for s in segs if s["speaker"] != "autre"]
    noms = [s["speaker"] for s in parlants]
    motifs = []
    if len(set(noms)) != 3:
        motifs.append(f"{len(set(noms))} intervenants détectés au lieu de 3")
    if len(parlants) != 3:
        motifs.append(f"{len(parlants)} segments de parole (attendu : 3 si chacun parle seul)")
    if any(s["speaker_conf"] < 0.5 for s in parlants):
        motifs.append("confiance < 0,5 sur au moins un segment")
    return motifs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--refs", action="store_true")
    ap.add_argument("--pilotes", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.refs:
        return construire_refs()
    eps = json.loads((DATA / "episodes.json").read_text(encoding="utf-8"))
    ids = a.ids or [e["id"] for e in eps if e["type"] == "minizode" and e["bonus_num"] in set(cfg["pilotes"])]
    (DATA / "segments").mkdir(exist_ok=True)
    rq = DATA / "review_queue.json"
    file_rev = json.loads(rq.read_text(encoding="utf-8")) if rq.exists() else {}
    for ep in ids:
        sortie = DATA / "segments" / f"{ep}.json"
        if sortie.exists() and not a.force:
            print(ep, ": déjà fait")
            continue
        segs, intro = decouper(ep)
        motifs = revue(segs, ep)
        if motifs:
            file_rev[ep] = motifs
        else:
            file_rev.pop(ep, None)
        ecrire_json(rq, file_rev, indent=1)  # file de revue d'abord, puis segments : un arrêt ne perd rien
        ecrire_json(sortie, segs, indent=1)
        print(f"{ep} (intro jusqu'à {intro:.0f}s) :", " | ".join(
            f"{s['t_start']:.0f}-{s['t_end']:.0f} {s['speaker']}({s['speaker_conf']})" for s in segs),
            "  ⚠ " + "; ".join(motifs) if motifs else "")
    ecrire_json(rq, file_rev, indent=1)


if __name__ == "__main__":
    main()
