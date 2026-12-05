#!/bin/bash
# Un lot : extraction + 2e passe + validation sur les N prochains épisodes découpés et pas encore extraits.
cd /e/claude_workspace/300plaisir; export PYTHONUTF8=1
N=${1:-2}
NEW=$(for f in data/segments/*.json; do i=$(basename $f .json); [ -f data/extractions/qwen3_14b_affine/$i.json ] || echo $i; done | head -$N | tr '\n' ' ')
[ -z "$NEW" ] && { echo "RIEN A FAIRE"; exit 0; }
echo "LOT : $NEW"
.venv/Scripts/python extract.py $NEW --run 2>&1 | grep -E "ERREUR"
.venv/Scripts/python affiner.py $NEW --run 2>&1 | grep -E "Error|erreur"
.venv/Scripts/python valider.py $NEW | grep -v TOTAL
.venv/Scripts/python - <<P
import json,sys
sys.stdout.reconfigure(encoding='utf-8')
e={x['id']:x for x in json.load(open('data/episodes.json',encoding='utf-8'))}
for ep in "$NEW".split():
    v=json.load(open(f'data/validation/{ep}.json',encoding='utf-8'));print('==',ep,e[ep]['titre'][:60])
    for r in v['recommandations']:
        if r['confiance']<0.8: print(f"  ? {r['recommandeur']} | {r['kind']} | {r['title_raw'][:45]} | conf {r['confiance']} {r['drapeaux']}")
    print('  sûres :',', '.join(r['title_raw'][:30] for r in v['recommandations'] if r['confiance']>=0.8))
    for o in v['oublis_probables']: print('  OUBLI',o['t'],o['texte'][:110])
    for o in v['blocs_longs_sans_reco']: print('  BLOC VIDE',o)
    for a in v['alertes_decoupage']: print('  DECOUPAGE',a)
P
