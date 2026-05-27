"""Tests des disclaimers AMF et de la détection de vocabulaire interdit."""
from __future__ import annotations

import pytest

from lead_capture_engine import (
    DISCLAIMER_AMF,
    VOCABULAIRE_INTERDIT,
    valider_vocabulaire_prudentiel,
)


def test_disclaimer_amf_non_vide():
    assert isinstance(DISCLAIMER_AMF, str)
    assert DISCLAIMER_AMF.strip()


def test_disclaimer_amf_contient_mention_obligatoire():
    assert "conseil en investissement personnalisé" in DISCLAIMER_AMF.lower()


def test_vocabulaire_interdit_non_vide():
    assert isinstance(VOCABULAIRE_INTERDIT, tuple)
    assert len(VOCABULAIRE_INTERDIT) >= 3


def test_vocabulaire_interdit_contient_termes_critiques():
    interdits_normalises = [v.lower() for v in VOCABULAIRE_INTERDIT]
    for terme in ("vous devez", "investissez dans", "votre stratégie est"):
        assert terme in interdits_normalises, f"Terme '{terme}' manquant"


def test_texte_propre_aucune_detection():
    texte = (
        "Voici un axe d'attention à creuser : la fiscalité de vos liquidités. "
        "Nous vous suggérons d'échanger avec le cabinet pour approfondir."
    )
    assert valider_vocabulaire_prudentiel(texte) == []


def test_detection_terme_unique():
    occurrences = valider_vocabulaire_prudentiel("Conclusion : vous devez agir vite.")
    assert occurrences == ["vous devez"]


def test_detection_plusieurs_termes():
    texte = "Vous devez agir. Investissez dans un PEA."
    occurrences = valider_vocabulaire_prudentiel(texte)
    assert "vous devez" in occurrences
    assert "investissez dans" in occurrences


def test_detection_case_insensitive():
    assert valider_vocabulaire_prudentiel("VOUS DEVEZ") == ["vous devez"]


def test_chaine_vide_aucune_detection():
    assert valider_vocabulaire_prudentiel("") == []
