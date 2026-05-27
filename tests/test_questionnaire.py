"""Tests de l'accès aux questions et de la validation des réponses + visiteur."""
from __future__ import annotations

import pytest

from lead_capture_engine import (
    ConfigTenant,
    Reponse,
    ReponsesInvalides,
    Visiteur,
    get_question,
    lister_questions,
    valider_reponses,
)


def _visiteur_valide() -> Visiteur:
    return Visiteur(email="alice@example.com", consentement_rgpd_donne_le="2026-05-27T10:00:00")


def _reponses_completes(config: ConfigTenant) -> list[Reponse]:
    """Construit un jeu de réponses valides pour toutes les questions obligatoires + Q8 vide."""
    reponses: list[Reponse] = []
    for q in config.questions:
        if q.type == "choix_unique":
            reponses.append(Reponse(q.code, q.options[0].code))
        elif q.type == "choix_multiple":
            reponses.append(Reponse(q.code, (q.options[0].code,)))
        elif q.type == "texte_libre":
            reponses.append(Reponse(q.code, ""))
    return reponses


def test_lister_questions(config_cabinet_cgp):
    questions = lister_questions(config_cabinet_cgp)
    assert len(questions) == 10
    assert questions[0].code == "q1"


def test_get_question_existante(config_cabinet_cgp):
    q = get_question(config_cabinet_cgp, "q5")
    assert q.code == "q5"


def test_get_question_inconnue(config_cabinet_cgp):
    with pytest.raises(KeyError):
        get_question(config_cabinet_cgp, "q999")


def test_jeu_complet_valide(config_cabinet_cgp):
    valider_reponses(
        config_cabinet_cgp, _reponses_completes(config_cabinet_cgp), _visiteur_valide()
    )


def test_question_obligatoire_manquante(config_cabinet_cgp):
    reps = [r for r in _reponses_completes(config_cabinet_cgp) if r.question_code != "q5"]
    with pytest.raises(ReponsesInvalides, match="q5"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_q8_texte_libre_optionnelle_peut_etre_vide(config_cabinet_cgp):
    # Q8 est optionnelle, valeur vide acceptée.
    reps = _reponses_completes(config_cabinet_cgp)
    valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_q8_texte_libre_accepte_500_chars(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q8":
            reps[i] = Reponse("q8", "x" * 500)
    valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_q8_texte_libre_refuse_501_chars(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q8":
            reps[i] = Reponse("q8", "x" * 501)
    with pytest.raises(ReponsesInvalides, match="max_chars"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_choix_unique_valeur_inconnue(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q1":
            reps[i] = Reponse("q1", "pas_un_code")
    with pytest.raises(ReponsesInvalides, match="pas_un_code"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_choix_multiple_valeur_inconnue(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", ("cession_entreprise", "non_existant"))
    with pytest.raises(ReponsesInvalides, match="non_existant"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_choix_multiple_obligatoire_tuple_vide_rejete(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", ())
    with pytest.raises(ReponsesInvalides, match="q3"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_question_inconnue_dans_reponses(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    reps.append(Reponse("q999", "x"))
    with pytest.raises(ReponsesInvalides, match="q999"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_reponse_dupliquee_rejete(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    reps.append(Reponse("q1", "moins_35"))
    with pytest.raises(ReponsesInvalides, match="dupliquée"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_email_visiteur_invalide(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    visiteur = Visiteur(email="pas-un-email", consentement_rgpd_donne_le="2026-05-27")
    with pytest.raises(ReponsesInvalides, match="email"):
        valider_reponses(config_cabinet_cgp, reps, visiteur)


def test_email_visiteur_vide(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    visiteur = Visiteur(email="", consentement_rgpd_donne_le="2026-05-27")
    with pytest.raises(ReponsesInvalides, match="email"):
        valider_reponses(config_cabinet_cgp, reps, visiteur)


def test_consentement_rgpd_absent_rejete(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    visiteur = Visiteur(email="alice@example.com", consentement_rgpd_donne_le="")
    with pytest.raises(ReponsesInvalides, match="consentement"):
        valider_reponses(config_cabinet_cgp, reps, visiteur)


def test_choix_unique_avec_tuple_au_lieu_de_str(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q1":
            reps[i] = Reponse("q1", ("moins_35",))
    with pytest.raises(ReponsesInvalides, match="q1"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())


def test_choix_multiple_avec_str_au_lieu_de_tuple(config_cabinet_cgp):
    reps = _reponses_completes(config_cabinet_cgp)
    for i, r in enumerate(reps):
        if r.question_code == "q3":
            reps[i] = Reponse("q3", "cession_entreprise")
    with pytest.raises(ReponsesInvalides, match="q3"):
        valider_reponses(config_cabinet_cgp, reps, _visiteur_valide())
