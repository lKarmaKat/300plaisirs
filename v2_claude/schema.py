"""Schéma des entrées extraites par Haiku (validé par pydantic)."""
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Entree(BaseModel):
    intervenant: Literal["Etienne", "Camille", "Clément", "inconnu"]
    type: Literal["oeuvre", "sujet"]
    kind: Literal["film", "serie", "musique", "livre", "bd", "jeu_video", "podcast",
                  "spectacle", "emission", "produit", "sujet", "autre"]
    titre_entendu: str
    titre: str
    titre_original: Optional[str] = None
    createur: Optional[str] = None
    annee: Optional[int] = None
    annee_source: Literal["dite", "deduite", "connue", "absente"] = "absente"
    avis: Literal["positif", "negatif", "mitige"]
    pourcentage_plaisir: Optional[int] = None
    t: int = Field(description="instant en secondes")
    citation: str
    resume: str
    confiance: Literal["haute", "moyenne", "basse"]
    doute: Optional[str] = None


class Resultat(BaseModel):
    entrees: list[Entree]
