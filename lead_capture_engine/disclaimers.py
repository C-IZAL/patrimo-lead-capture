"""Garde-fous AMF : disclaimer en pied et détection de vocabulaire interdit.

Gravé en dur dans le moteur — non désactivable via YAML (cadrage produit §8).
"""
from __future__ import annotations

DISCLAIMER_AMF: str = (
    "Ce document ne constitue pas un conseil en investissement personnalisé."
)

VOCABULAIRE_INTERDIT: tuple[str, ...] = (
    "vous devez",
    "investissez dans",
    "votre stratégie est",
    "nous recommandons d'acheter",
    "placez votre argent",
)


def valider_vocabulaire_prudentiel(texte: str) -> list[str]:
    """Retourne la liste des termes interdits détectés dans `texte` (insensible à la casse).

    Liste vide si tout est propre.
    """
    if not texte:
        return []
    texte_normalise = texte.lower()
    return [terme for terme in VOCABULAIRE_INTERDIT if terme in texte_normalise]
