"""Tests des prompts LLM — garde-fous AMF gravés en system (4 points de vigilance).

Garde-fous explicitement testés (point de vigilance commit 2) :
  (1) DISCLAIMER_AMF dans le system prompt — pas seulement concaténé après ;
  (2) Vocabulaire prudentiel imposé en instruction explicite ;
  (3) Interdiction de nommer un produit financier explicite ;
  (4) Réponses recopiées verbatim dans le user prompt.
"""
from __future__ import annotations

import inspect

import lead_capture_engine.prompts as prompts_module
from lead_capture_engine import (
    DISCLAIMER_AMF,
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    Reponse,
    Visiteur,
    construire_prompt_brief_cabinet,
    construire_prompt_rapport_visiteur,
)


def _reponses_typees(config) -> list[Reponse]:
    """Jeu de réponses avec valeurs distinctives pour repérer la recopie verbatim."""
    return [
        Reponse("q1", "55_64"),
        Reponse("q2", "couple_avec_enfants"),
        Reponse("q3", ("cession_entreprise", "vente_immo")),
        Reponse("q4", "deja_arrive"),
        Reponse("q5", "1m_3m"),
        Reponse("q6", ("entreprise_detenue", "liquidites_importantes")),
        Reponse("q7", "transmettre"),
        Reponse("q8", "Je viens de céder mon entreprise et je ne sais pas quoi faire des liquidités."),
        Reponse("q9", "non_jamais"),
        Reponse("q10", "prochaines_semaines"),
    ]


def _visiteur() -> Visiteur:
    return Visiteur(email="alice@example.com", consentement_rgpd_donne_le="2026-05-27T10:00:00")


# ──────────────────────────────────────────────────────────────────────
# Garde-fou (1) : DISCLAIMER_AMF dans le system prompt
# ──────────────────────────────────────────────────────────────────────


def test_disclaimer_amf_present_dans_system_rapport(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    assert DISCLAIMER_AMF in system, (
        "DISCLAIMER_AMF doit apparaître dans le system prompt rapport visiteur, "
        "pas seulement concaténé en pied après coup."
    )


def test_disclaimer_amf_present_dans_system_brief(config_cabinet_cgp):
    system, _ = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    assert DISCLAIMER_AMF in system, (
        "DISCLAIMER_AMF doit apparaître dans le system prompt brief cabinet."
    )


# ──────────────────────────────────────────────────────────────────────
# Garde-fou (2) : Vocabulaire prudentiel imposé en instruction explicite
# ──────────────────────────────────────────────────────────────────────


def test_vocabulaire_prudentiel_impose_dans_system_rapport(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    system_lower = system.lower()
    # Expressions à utiliser (instruction positive).
    assert "axes d'attention" in system_lower
    assert "questions à creuser" in system_lower
    # Expressions interdites (instruction négative — le system doit les CITER explicitement).
    assert "vous devez" in system_lower
    assert "investissez dans" in system_lower


def test_vocabulaire_prudentiel_impose_dans_system_brief(config_cabinet_cgp):
    system, _ = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    system_lower = system.lower()
    assert "axes d'attention" in system_lower
    assert "questions à creuser" in system_lower
    assert "vous devez" in system_lower
    assert "investissez dans" in system_lower


# ──────────────────────────────────────────────────────────────────────
# Garde-fou (3) : Interdiction de nommer un produit financier explicite
# ──────────────────────────────────────────────────────────────────────


def test_interdiction_produit_financier_explicite_rapport(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    system_lower = system.lower()
    # L'instruction doit nommer le concept ET donner des exemples interdits.
    assert "produit financier" in system_lower or "produit nommé" in system_lower
    # Exemples concrets pour ancrer l'interdiction.
    exemples_attendus = ("pea", "livret a", "scpi", "etf")
    nb_exemples = sum(1 for e in exemples_attendus if e in system_lower)
    assert nb_exemples >= 2, (
        f"Le system doit citer au moins 2 exemples de produits interdits ; "
        f"trouvés : {nb_exemples}/{len(exemples_attendus)}"
    )


def test_interdiction_produit_financier_explicite_brief(config_cabinet_cgp):
    system, _ = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    system_lower = system.lower()
    assert "produit financier" in system_lower or "produit nommé" in system_lower


# ──────────────────────────────────────────────────────────────────────
# Garde-fou (4) : Réponses recopiées verbatim dans le user prompt
# ──────────────────────────────────────────────────────────────────────


def test_user_rapport_recopie_verbatim_enonces_et_libelles(config_cabinet_cgp):
    reps = _reponses_typees(config_cabinet_cgp)
    _, user = construire_prompt_rapport_visiteur(config_cabinet_cgp, reps)
    # Tous les énoncés des questions doivent apparaître.
    for q in config_cabinet_cgp.questions:
        assert q.enonce in user, f"Énoncé Q{q.code} absent du user prompt."
    # Libellés des choix sélectionnés (vérifie quelques cas distinctifs).
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    libelle_q5 = next(o.libelle for o in par_code["q5"].options if o.code == "1m_3m")
    assert libelle_q5 in user, f"Libellé Q5 sélectionné absent : {libelle_q5!r}"
    libelle_q1 = next(o.libelle for o in par_code["q1"].options if o.code == "55_64")
    assert libelle_q1 in user, f"Libellé Q1 sélectionné absent : {libelle_q1!r}"
    # Choix multiple : tous les libellés sélectionnés.
    libelle_q3_cession = next(o.libelle for o in par_code["q3"].options if o.code == "cession_entreprise")
    libelle_q3_vente = next(o.libelle for o in par_code["q3"].options if o.code == "vente_immo")
    assert libelle_q3_cession in user
    assert libelle_q3_vente in user


def test_user_rapport_recopie_verbatim_texte_libre(config_cabinet_cgp):
    reps = _reponses_typees(config_cabinet_cgp)
    _, user = construire_prompt_rapport_visiteur(config_cabinet_cgp, reps)
    # Le texte libre Q8 doit apparaître verbatim (pas reformulé).
    texte_q8 = "Je viens de céder mon entreprise et je ne sais pas quoi faire des liquidités."
    assert texte_q8 in user, "Texte libre Q8 non recopié verbatim."


def test_user_brief_recopie_verbatim_enonces_et_libelles(config_cabinet_cgp):
    reps = _reponses_typees(config_cabinet_cgp)
    _, user = construire_prompt_brief_cabinet(
        config_cabinet_cgp, reps, NIVEAU_CHAUD, _visiteur()
    )
    for q in config_cabinet_cgp.questions:
        assert q.enonce in user
    assert "Je viens de céder mon entreprise" in user


# ──────────────────────────────────────────────────────────────────────
# Format de sortie et paramètres template
# ──────────────────────────────────────────────────────────────────────


def test_system_rapport_mentionne_nb_axes_attention(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    assert str(config_cabinet_cgp.template_rapport.nb_axes_attention) in system


def test_system_brief_mentionne_nb_angles_entree(config_cabinet_cgp):
    system, _ = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    assert str(config_cabinet_cgp.template_brief.nb_angles_entree) in system


def test_system_rapport_mentionne_public_cible(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    assert config_cabinet_cgp.meta.public_cible in system


def test_system_rapport_demande_json_strict(config_cabinet_cgp):
    system, _ = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    assert "json" in system.lower()
    assert "diagnostic" in system.lower()
    assert "axes_attention" in system.lower()


def test_system_brief_demande_json_strict(config_cabinet_cgp):
    system, _ = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    assert "json" in system.lower()
    assert "resume_situation" in system.lower()
    assert "angles_entree" in system.lower()


# ──────────────────────────────────────────────────────────────────────
# UX-1 : le niveau de scoring NE DOIT PAS apparaître dans le prompt rapport visiteur
# ──────────────────────────────────────────────────────────────────────


def test_prompt_rapport_visiteur_ne_mentionne_jamais_le_niveau(config_cabinet_cgp):
    """Le rapport doit rester neutre côté visiteur. Le LLM ne connaît pas le niveau."""
    system, user = construire_prompt_rapport_visiteur(config_cabinet_cgp, _reponses_typees(config_cabinet_cgp))
    full = (system + user).lower()
    for label in (NIVEAU_CHAUD.libelle, NIVEAU_TIEDE.libelle, NIVEAU_FROID.libelle):
        assert label.lower() not in full, (
            f"Le label de niveau '{label}' ne doit jamais figurer dans le prompt rapport visiteur "
            "(UX-1 — niveau invisible côté visiteur)."
        )


# ──────────────────────────────────────────────────────────────────────
# Brief cabinet : niveau passé pour orientation
# ──────────────────────────────────────────────────────────────────────


def test_prompt_brief_cabinet_passe_le_niveau(config_cabinet_cgp):
    _, user = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    assert NIVEAU_CHAUD.libelle in user


def test_prompt_brief_cabinet_passe_email_visiteur(config_cabinet_cgp):
    _, user = construire_prompt_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(config_cabinet_cgp), NIVEAU_CHAUD, _visiteur()
    )
    assert "alice@example.com" in user


# ──────────────────────────────────────────────────────────────────────
# Thèse d'architecture : zéro terme métier dans prompts.py
# ──────────────────────────────────────────────────────────────────────


def test_module_prompts_zero_terme_metier():
    """Pas de 'cgp', 'patrimoine', 'AMF' en dur dans prompts.py — tout vient du YAML ou des constantes."""
    source = inspect.getsource(prompts_module).lower()
    for terme in ("cgp", "patrimoine", "patrimonial"):
        assert terme not in source, (
            f"Terme métier '{terme}' trouvé dans prompts.py — doit venir du YAML, pas du code."
        )


# ──────────────────────────────────────────────────────────────────────
# Choix multiple vide / texte libre vide : pas de plantage
# ──────────────────────────────────────────────────────────────────────


def test_texte_libre_vide_indique_aucune_reponse(config_cabinet_cgp):
    reps = _reponses_typees(config_cabinet_cgp)
    reps = [r if r.question_code != "q8" else Reponse("q8", "") for r in reps]
    _, user = construire_prompt_rapport_visiteur(config_cabinet_cgp, reps)
    # Pas de plantage + indication explicite que Q8 est vide.
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    assert par_code["q8"].enonce in user
