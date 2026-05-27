"""Scoring déterministe à 3 critères (fonctions pures, sans LLM).

Le moteur ne connaît pas le sens métier des critères : il évalue 3 règles abstraites
définies dans la configuration tenant.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from .models import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    ConfigTenant,
    NiveauLead,
    RegleCritere,
    Reponse,
    Verification,
)

EtatCritere = Literal["VRAI", "FAUX", "INFO_MANQUANTE"]


def evaluer(config: ConfigTenant, reponses: Sequence[Reponse]) -> NiveauLead:
    """Évalue un jeu de réponses et retourne le niveau de lead.

    Algorithme :
      1. Pour chaque critère du `ParametresScoring`, on calcule un état parmi
         {VRAI, FAUX, INFO_MANQUANTE}. INFO_MANQUANTE n'est possible que pour
         le critère 1 (le seul qui supporte un cas "info manquante" via la
         configuration `info_manquante`).
      2. On compte les critères VRAIS (INFO_MANQUANTE ne compte pas comme VRAI).
      3. Niveau :
           - 3 VRAIS → Chaud
           - 2 VRAIS → Tiède
           - ≤ 1 VRAI → Froid

    Conséquence importante (règle dite "info manquante ne promeut jamais Chaud") :
    si le critère 1 est INFO_MANQUANTE et que les critères 2 et 3 sont VRAIS,
    le lead est qualifié Tiède (2 vrais), JAMAIS Chaud. Un visiteur qui déclenche
    le cas "info manquante" reste donc plafonné à Tiède même si tous les autres
    signaux sont au vert. Idem pour Froid si moins de 2 autres critères sont VRAIS.
    """
    params = config.parametres_scoring
    reponses_par_code = {r.question_code: r for r in reponses}

    etats = [
        _evaluer_critere(params.critere_1, reponses_par_code),
        _evaluer_critere(params.critere_2, reponses_par_code),
        _evaluer_critere(params.critere_3, reponses_par_code),
    ]
    nb_vrais = sum(1 for e in etats if e == "VRAI")

    if nb_vrais == 3:
        return NIVEAU_CHAUD
    if nb_vrais == 2:
        return NIVEAU_TIEDE
    return NIVEAU_FROID


def _evaluer_critere(
    regle: RegleCritere, reponses_par_code: dict[str, Reponse]
) -> EtatCritere:
    if regle.info_manquante is not None and _verifier(
        regle.info_manquante, reponses_par_code
    ):
        return "INFO_MANQUANTE"
    for v in regle.verifications:
        if not _verifier(v, reponses_par_code):
            return "FAUX"
    return "VRAI"


def _verifier(verif: Verification, reponses_par_code: dict[str, Reponse]) -> bool:
    """Une vérification est vraie ssi la réponse appartient (ou intersecte) `valeurs_attendues`.

    - choix_unique / texte_libre : valeur str → match si ∈ valeurs_attendues
    - choix_multiple : valeur tuple → match si intersection non vide
    """
    reponse = reponses_par_code.get(verif.question_code)
    if reponse is None:
        return False
    valeurs_attendues = set(verif.valeurs_attendues)
    if isinstance(reponse.valeur, tuple):
        return any(v in valeurs_attendues for v in reponse.valeur)
    return reponse.valeur in valeurs_attendues
