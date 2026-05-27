"""Tests du scoring déterministe + cas dédiés "info manquante" (ajustement #1)."""
from __future__ import annotations

import pytest

from lead_capture_engine import (
    ConfigTenant,
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    Reponse,
    evaluer,
)


def _reponses(
    config: ConfigTenant,
    *,
    c1: bool,
    c2: bool,
    c3: bool,
    c1_info_manquante: bool = False,
) -> list[Reponse]:
    """Construit un jeu complet de réponses pour piloter chaque critère à on/off.

    c1 (Q5 patrimoine), c2 (Q3+Q4 déclencheur+horizon), c3 (Q10 horizon décision).
    Si c1_info_manquante=True, Q5 = "prefere_pas_repondre" (le drapeau c1 est alors ignoré).
    Autres questions remplies avec des valeurs neutres mais valides.
    """
    if c1_info_manquante:
        q5 = "prefere_pas_repondre"
    else:
        q5 = "1m_3m" if c1 else "moins_250k"

    q3 = ("cession_entreprise",) if c2 else ("aucun_evenement",)
    q4 = "deja_arrive" if c2 else "lointain"
    q10 = "prochaines_semaines" if c3 else "pas_de_presse"

    return [
        Reponse("q1", "45_54"),
        Reponse("q2", "couple_avec_enfants"),
        Reponse("q3", q3),
        Reponse("q4", q4),
        Reponse("q5", q5),
        Reponse("q6", ("assurance_vie",)),
        Reponse("q7", "transmettre"),
        Reponse("q8", ""),
        Reponse("q9", "non_jamais"),
        Reponse("q10", q10),
    ]


# ──────────────────────────────────────────────────────────────────────
# Matrice 8 cas standards (3 critères × on/off)
# ──────────────────────────────────────────────────────────────────────


def test_3_criteres_vrais_donne_chaud(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=True, c2=True, c3=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_CHAUD


def test_c1_et_c2_vrais_donne_tiede(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=True, c2=True, c3=False)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_TIEDE


def test_c1_et_c3_vrais_donne_tiede(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=True, c2=False, c3=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_TIEDE


def test_c2_et_c3_vrais_donne_tiede(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=False, c2=True, c3=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_TIEDE


def test_c1_seul_vrai_donne_froid(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=True, c2=False, c3=False)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


def test_c2_seul_vrai_donne_froid(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=False, c2=True, c3=False)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


def test_c3_seul_vrai_donne_froid(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=False, c2=False, c3=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


def test_aucun_critere_vrai_donne_froid(config_cabinet_cgp):
    reps = _reponses(config_cabinet_cgp, c1=False, c2=False, c3=False)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


# ──────────────────────────────────────────────────────────────────────
# 3 cas dédiés info manquante Q5 (AJUSTEMENT #1 du plan)
# ──────────────────────────────────────────────────────────────────────


def test_info_manquante_q5_plus_c2_c3_vrais_donne_tiede(config_cabinet_cgp):
    """Q5=prefere_pas_repondre + c2 vrai + c3 vrai → Tiède (JAMAIS Chaud)."""
    reps = _reponses(config_cabinet_cgp, c1=False, c2=True, c3=True, c1_info_manquante=True)
    niveau = evaluer(config_cabinet_cgp, reps)
    assert niveau == NIVEAU_TIEDE
    assert niveau != NIVEAU_CHAUD, (
        "Q5 'info manquante' ne doit JAMAIS promouvoir Chaud, plafond Tiède."
    )


def test_info_manquante_q5_plus_un_seul_autre_vrai_donne_froid(config_cabinet_cgp):
    """Q5=prefere_pas_repondre + c2 vrai + c3 faux → Froid (1 vrai)."""
    reps = _reponses(config_cabinet_cgp, c1=False, c2=True, c3=False, c1_info_manquante=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


def test_info_manquante_q5_plus_zero_autre_vrai_donne_froid(config_cabinet_cgp):
    """Q5=prefere_pas_repondre + c2 faux + c3 faux → Froid (0 vrai)."""
    reps = _reponses(config_cabinet_cgp, c1=False, c2=False, c3=False, c1_info_manquante=True)
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_FROID


# ──────────────────────────────────────────────────────────────────────
# Vérifications de la sémantique des critères composés
# ──────────────────────────────────────────────────────────────────────


def test_critere_2_compose_AND_q3_ok_q4_ko_donne_faux(config_cabinet_cgp):
    """Critère 2 (Q3 ET Q4) doit être faux si une seule des 2 vérifs passe."""
    reps = _reponses(config_cabinet_cgp, c1=True, c2=False, c3=True)
    # On force Q3 OK (déclencheur réel) mais Q4 reste KO (lointain).
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", ("cession_entreprise",))
        if r.question_code == "q4":
            reps[i] = Reponse("q4", "lointain")
    # c1 + c3 vrais (2 critères), c2 faux → Tiède (pas Chaud).
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_TIEDE


def test_critere_2_multi_choix_intersection_non_vide(config_cabinet_cgp):
    """Critère sur question multi : intersection non vide suffit."""
    reps = _reponses(config_cabinet_cgp, c1=True, c2=True, c3=True)
    # Q3 contient cession_entreprise + aucun_evenement → intersection non vide → OK.
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", ("aucun_evenement", "cession_entreprise"))
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_CHAUD


def test_critere_2_multi_choix_aucune_intersection(config_cabinet_cgp):
    """Critère sur question multi : aucune intersection → critère faux."""
    reps = _reponses(config_cabinet_cgp, c1=True, c2=True, c3=True)
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", ("aucun_evenement", "reflexion_generale"))
    # c1 + c3 vrais, c2 maintenant faux → 2 vrais → Tiède.
    assert evaluer(config_cabinet_cgp, reps) == NIVEAU_TIEDE
