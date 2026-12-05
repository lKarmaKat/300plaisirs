#!/bin/bash
# Traite tous les mini-zodes : téléchargement, transcription, empreintes+découpage. Reprenable.
cd /e/claude_workspace/300plaisir
export PYTHONUTF8=1
.venv/Scripts/python ingest.py --download --all
.venv/Scripts/python transcribe.py --all
IDS=$(.venv/Scripts/python -c "import json;print(' '.join(e['id'] for e in json.load(open('data/episodes.json',encoding='utf-8')) if e['type']=='minizode'))")
.venv/Scripts/python segment.py $IDS
echo FINI
