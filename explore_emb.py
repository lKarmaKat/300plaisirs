"""Exploration : empreintes vocales par fenêtres de 3 s (ECAPA, CPU)."""
import sys, numpy as np, librosa, torch
from speechbrain.inference.speaker import EncoderClassifier
clf = EncoderClassifier.from_hparams(source="data/ecapa", savedir="data/ecapa", local_strategy=__import__("speechbrain.utils.fetching",fromlist=["x"]).LocalStrategy.COPY, run_opts={"device":"cpu"})
for i in sys.argv[1:]:
    y,_ = librosa.load(f"data/audio/{i}.mp3", sr=16000)
    W,H = 48000, 24000
    starts = list(range(0, len(y)-W, H))
    ems=[];ts=[];en=[]
    for k in range(0,len(starts),32):
        b=starts[k:k+32]
        x=torch.tensor(np.stack([y[s:s+W] for s in b]))
        with torch.no_grad(): e=clf.encode_batch(x).squeeze(1).numpy()
        ems.append(e); ts+= [s/16000 for s in b]; en+=[float(np.sqrt((y[s:s+W]**2).mean())) for s in b]
    np.savez(f"data/emb/{i}.npz", emb=np.concatenate(ems), t=np.array(ts), rms=np.array(en))
    print(i, len(ts))
