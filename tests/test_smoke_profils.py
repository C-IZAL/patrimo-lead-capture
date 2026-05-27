"""Tests des 5 profils canoniques (ajustement #3 du plan).

Rejoue chaque profil contre le scoring déterministe et vérifie qu'il valide
côté questionnaire. Garantit la non-régression du scoring sur la matrice de
référence à chaque pytest.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from lead_capture_engine.smoke_test import (
    charger_profils,
    executer_offline,
)

_CHEMIN_PROFILS = Path(__file__).resolve().parent / "fixtures" / "smoke_profils.yaml"


def test_charger_profils_retourne_5_profils():
    profils = charger_profils(_CHEMIN_PROFILS)
    assert len(profils) == 5


def test_chaque_profil_a_un_nom_et_un_niveau_attendu():
    profils = charger_profils(_CHEMIN_PROFILS)
    for p in profils:
        assert p.nom
        assert p.niveau_attendu.code in {"chaud", "tiede", "froid"}


@pytest.mark.parametrize("index", range(5))
def test_profil_executer_offline(config_cabinet_cgp, index):
    """Boucle paramétrée : chaque profil doit donner exactement son niveau attendu."""
    profils = charger_profils(_CHEMIN_PROFILS)
    profil = profils[index]
    ok, message = executer_offline(config_cabinet_cgp, profil)
    assert ok, (
        f"Profil {profil.nom!r} : {message}. "
        f"Niveau attendu : {profil.niveau_attendu.code}."
    )


def test_profil_4_couvre_ajustement_1(config_cabinet_cgp):
    """Le profil 4 doit explicitement utiliser Q5=prefere_pas_repondre."""
    profils = charger_profils(_CHEMIN_PROFILS)
    profil4 = profils[3]
    q5 = next(r for r in profil4.reponses if r.question_code == "q5")
    assert q5.valeur == "prefere_pas_repondre"
    assert profil4.niveau_attendu.code == "tiede"


def test_profil_5_q8_a_500_chars_exactement(config_cabinet_cgp):
    """Le profil 5 valide la borne supérieure technique Q8."""
    profils = charger_profils(_CHEMIN_PROFILS)
    profil5 = profils[4]
    q8 = next(r for r in profil5.reponses if r.question_code == "q8")
    assert isinstance(q8.valeur, str)
    assert len(q8.valeur) == 500
