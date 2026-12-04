"""Chargement minimal du fichier .env (sans dépendance)."""
import os
from pathlib import Path


def charger_env(chemin: str | Path = ".env") -> None:
    """Lit KEY=VALUE ligne par ligne et complète os.environ sans écraser l'existant."""
    p = Path(chemin)
    if not p.exists():
        return
    for ligne in p.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, _, val = ligne.partition("=")
        os.environ.setdefault(cle.strip(), val.strip().strip('"').strip("'"))
