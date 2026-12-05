"""Utilitaires : écriture atomique (fichier temporaire puis renommage) pour qu'un arrêt en cours
d'écriture ne laisse jamais un fichier tronqué."""
import json, os
from pathlib import Path


def ecrire_texte(chemin, texte: str) -> None:
    p = Path(chemin)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(texte, encoding="utf-8")
    os.replace(tmp, p)


def ecrire_json(chemin, obj, indent=None) -> None:
    ecrire_texte(chemin, json.dumps(obj, ensure_ascii=False, indent=indent))
