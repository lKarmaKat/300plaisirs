import numpy as np, json, sys
from sklearn.cluster import AgglomerativeClustering
from sklearn.preprocessing import normalize
from scipy.sparse import diags
sys.stdout.reconfigure(encoding='utf-8')
K={'0050':4,'0122':4,'0134':4,'0124':5}
for i in K:
    d=np.load(f'data/emb/{i}.npz'); ok=np.where(d['t']>=50)[0]
    X=normalize(d['emb'][ok]); n=len(ok)
    conn=diags([1,1],[-1,1],shape=(n,n))
    lab=AgglomerativeClustering(K[i],linkage='ward',connectivity=conn).fit_predict(X)
    tr=json.load(open(f'data/transcripts/{i}.json',encoding='utf-8'))['segments']
    print('=====',i)
    st=0
    for k in range(1,n+1):
        if k==n or lab[k]!=lab[st]:
            a=d['t'][ok[st]]; b=d['t'][ok[k-1]]+3
            txt=next((s['text'][:90] for s in tr if s['end']>a+1),'')
            print(f'{a:6.0f}-{b:6.0f} ({b-a:4.0f}s) c{lab[st]} | {txt}')
            st=k
