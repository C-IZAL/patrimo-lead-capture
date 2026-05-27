"""Tests de la génération rapport visiteur + brief cabinet via client Anthropic mocké.

Inclut le test anti-hallucination automatisé (ajustement #4 du plan v2) :
détection des libellés d'options NON choisies présents dans la sortie LLM.
"""
from __future__ import annotations

import json

import pytest

from lead_capture_engine import (
    DISCLAIMER_AMF,
    NIVEAU_CHAUD,
    AngleEntree,
    AxeAttention,
    Brief,
    Rapport,
    RapportInvalide,
    Reponse,
    Visiteur,
    generer_brief_cabinet,
    generer_rapport_visiteur,
)
from lead_capture_engine.generator import (
    BriefInvalide,
    rendu_texte_brief,
    rendu_texte_rapport,
    verifier_aucune_donnee_inventee,
)


# ──────────────────────────────────────────────────────────────────────
# Mocks client Anthropic
# ──────────────────────────────────────────────────────────────────────


class _BlocTexte:
    def __init__(self, text: str) -> None:
        self.text = text
        self.type = "text"


class _ReponseLLM:
    def __init__(self, text: str) -> None:
        self.content = [_BlocTexte(text)]


class _MockMessages:
    def __init__(self, reponses: list, appels: list) -> None:
        self._reponses = reponses
        self.appels = appels

    def create(self, **kwargs):
        self.appels.append(kwargs)
        if not self._reponses:
            raise AssertionError("Mock client : plus de réponses canned disponibles.")
        return self._reponses.pop(0)


class _ClientMock:
    def __init__(self, reponses_canned: list) -> None:
        self.appels: list = []
        self.messages = _MockMessages(list(reponses_canned), self.appels)


# ──────────────────────────────────────────────────────────────────────
# Fixtures de données
# ──────────────────────────────────────────────────────────────────────


def _reponses_typees() -> list[Reponse]:
    return [
        Reponse("q1", "55_64"),
        Reponse("q2", "couple_avec_enfants"),
        Reponse("q3", ("cession_entreprise",)),
        Reponse("q4", "deja_arrive"),
        Reponse("q5", "1m_3m"),
        Reponse("q6", ("entreprise_detenue", "liquidites_importantes")),
        Reponse("q7", "transmettre"),
        Reponse("q8", "Cession en cours, beaucoup de liquidités à placer."),
        Reponse("q9", "non_jamais"),
        Reponse("q10", "prochaines_semaines"),
    ]


def _visiteur() -> Visiteur:
    return Visiteur(email="alice@example.com", consentement_rgpd_donne_le="2026-05-27T10:00:00")


def _rapport_json_valide(nb_axes: int = 3) -> str:
    return json.dumps(
        {
            "diagnostic": "Votre situation présente plusieurs leviers à explorer ensemble.",
            "axes_attention": [
                {"titre": f"Axe {i}", "explication": "Explication factuelle ancrée sur les réponses."}
                for i in range(1, nb_axes + 1)
            ],
        }
    )


def _brief_json_valide(nb_angles: int = 2) -> str:
    return json.dumps(
        {
            "resume_situation": "Visiteur en phase post-cession, recherche d'accompagnement.",
            "angles_entree": [
                {"titre": f"Angle {i}", "pourquoi": "Justification factuelle."}
                for i in range(1, nb_angles + 1)
            ],
            "points_attention": ["Aucun conseiller actuel — opportunité d'accompagnement."],
        }
    )


@pytest.fixture(autouse=True)
def _isoler_env(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-mock")


# ──────────────────────────────────────────────────────────────────────
# Rapport visiteur — happy path + variantes de parse
# ──────────────────────────────────────────────────────────────────────


def test_generer_rapport_visiteur_ok(config_cabinet_cgp):
    client = _ClientMock([_ReponseLLM(_rapport_json_valide(3))])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert isinstance(rapport, Rapport)
    assert rapport.diagnostic.startswith("Votre situation")
    assert len(rapport.axes_attention) == 3
    assert all(isinstance(a, AxeAttention) for a in rapport.axes_attention)


def test_generer_rapport_disclaimer_grave_dans_champ(config_cabinet_cgp):
    client = _ClientMock([_ReponseLLM(_rapport_json_valide(3))])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert rapport.disclaimer == DISCLAIMER_AMF


def test_generer_rapport_invitation_depuis_config(config_cabinet_cgp):
    """L'invitation vient du YAML (déterministe), pas du LLM."""
    client = _ClientMock([_ReponseLLM(_rapport_json_valide(3))])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert rapport.invitation == config_cabinet_cgp.template_rapport.invitation


def test_generer_rapport_appelle_api_avec_bon_modele(config_cabinet_cgp):
    client = _ClientMock([_ReponseLLM(_rapport_json_valide(3))])
    generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert len(client.appels) == 1
    appel = client.appels[0]
    assert appel["model"] == "claude-sonnet-4-6"
    assert appel["system"]
    assert appel["messages"][0]["role"] == "user"
    assert appel["messages"][0]["content"]


def test_generer_rapport_tolere_fenced_json(config_cabinet_cgp):
    texte = "```json\n" + _rapport_json_valide(3) + "\n```"
    client = _ClientMock([_ReponseLLM(texte)])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert len(rapport.axes_attention) == 3


def test_generer_rapport_tolere_prose_autour_du_json(config_cabinet_cgp):
    texte = "Voici votre rapport :\n\n" + _rapport_json_valide(3) + "\n\nBonne lecture."
    client = _ClientMock([_ReponseLLM(texte)])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert len(rapport.axes_attention) == 3


def test_generer_rapport_retry_puis_succes(config_cabinet_cgp):
    client = _ClientMock([
        _ReponseLLM("ceci n'est pas du JSON"),
        _ReponseLLM(_rapport_json_valide(3)),
    ])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    assert len(rapport.axes_attention) == 3
    assert len(client.appels) == 2


def test_generer_rapport_echec_definitif(config_cabinet_cgp):
    client = _ClientMock([
        _ReponseLLM("encore pas JSON"),
        _ReponseLLM("toujours pas JSON"),
    ])
    with pytest.raises(RapportInvalide):
        generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)


def test_generer_rapport_mauvais_nb_axes(config_cabinet_cgp):
    bad = _rapport_json_valide(2)
    client = _ClientMock([_ReponseLLM(bad), _ReponseLLM(bad)])
    with pytest.raises(RapportInvalide, match="axes_attention"):
        generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)


def test_generer_rapport_diagnostic_vide(config_cabinet_cgp):
    bad = json.dumps(
        {
            "diagnostic": "   ",
            "axes_attention": [
                {"titre": "T", "explication": "E"} for _ in range(3)
            ],
        }
    )
    client = _ClientMock([_ReponseLLM(bad), _ReponseLLM(bad)])
    with pytest.raises(RapportInvalide, match="diagnostic"):
        generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)


def test_generer_rapport_axe_champ_manquant(config_cabinet_cgp):
    bad = json.dumps(
        {
            "diagnostic": "Diagnostic OK.",
            "axes_attention": [{"titre": "T"} for _ in range(3)],
        }
    )
    client = _ClientMock([_ReponseLLM(bad), _ReponseLLM(bad)])
    with pytest.raises(RapportInvalide, match="explication"):
        generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)


# ──────────────────────────────────────────────────────────────────────
# Brief cabinet — happy path + structure
# ──────────────────────────────────────────────────────────────────────


def test_generer_brief_cabinet_ok(config_cabinet_cgp):
    client = _ClientMock([_ReponseLLM(_brief_json_valide(2))])
    brief = generer_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(), NIVEAU_CHAUD, _visiteur(), client=client
    )
    assert isinstance(brief, Brief)
    assert brief.resume_situation.startswith("Visiteur en phase post-cession")
    assert len(brief.angles_entree) == 2
    assert all(isinstance(a, AngleEntree) for a in brief.angles_entree)
    assert brief.disclaimer == DISCLAIMER_AMF


def test_generer_brief_mauvais_nb_angles(config_cabinet_cgp):
    bad = _brief_json_valide(1)
    client = _ClientMock([_ReponseLLM(bad), _ReponseLLM(bad)])
    with pytest.raises(BriefInvalide, match="angles_entree"):
        generer_brief_cabinet(
            config_cabinet_cgp, _reponses_typees(), NIVEAU_CHAUD, _visiteur(), client=client
        )


def test_generer_brief_echec_definitif(config_cabinet_cgp):
    client = _ClientMock([
        _ReponseLLM("pas JSON"),
        _ReponseLLM("pas JSON non plus"),
    ])
    with pytest.raises(BriefInvalide):
        generer_brief_cabinet(
            config_cabinet_cgp, _reponses_typees(), NIVEAU_CHAUD, _visiteur(), client=client
        )


# ──────────────────────────────────────────────────────────────────────
# Anti-hallucination automatisé (AJUSTEMENT #4 du plan v2)
# ──────────────────────────────────────────────────────────────────────


def test_anti_hallucination_propre_aucune_detection(config_cabinet_cgp):
    """Texte qui ne mentionne aucun libellé d'option non choisie → liste vide."""
    texte = (
        "Vous traversez une phase clé. Vos liquidités importantes méritent d'être "
        "structurées. Trois axes d'attention émergent : la diversification, la "
        "préparation de la transmission, l'horizon fiscal."
    )
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    assert detections == []


def test_anti_hallucination_detecte_libelle_non_choisi(config_cabinet_cgp):
    """Texte qui mentionne 'Vente immobilière' alors que Q3 = cession seule → détecté."""
    texte = "Votre vente immobilière récente vous donne de la marge de manœuvre."
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    # "Vente immobilière" est le libellé Q3 option "vente_immo" — NON sélectionnée.
    detections_lower = [d.lower() for d in detections]
    assert any("vente immobilière" in d for d in detections_lower), (
        f"Hallucination 'Vente immobilière' devait être détectée. Trouvé : {detections}"
    )


def test_anti_hallucination_detecte_montant_non_choisi(config_cabinet_cgp):
    """Q5 = '1m_3m'. Le LLM dit '250 000 € à 500 000 €' → hallucination détectée."""
    texte = "Avec un patrimoine entre 250 000 € à 500 000 €, plusieurs options s'offrent à vous."
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    detections_lower = [d.lower() for d in detections]
    assert any("250 000" in d for d in detections_lower), (
        f"Hallucination de montant Q5 devait être détectée. Trouvé : {detections}"
    )


def test_anti_hallucination_libelle_choisi_pas_detecte(config_cabinet_cgp):
    """'Cession d'entreprise' EST choisie en Q3 → ne doit PAS être détectée."""
    texte = "Votre cession d'entreprise est l'événement structurant de cette réflexion."
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    detections_lower = [d.lower() for d in detections]
    assert not any("cession d'entreprise" in d for d in detections_lower), (
        f"Le libellé choisi 'Cession d'entreprise' ne doit PAS être détecté. Trouvé : {detections}"
    )


def test_anti_hallucination_pipeline_rapport_clean(config_cabinet_cgp):
    """Pipeline end-to-end : mock LLM clean → rapport généré → aucune hallucination détectée."""
    client = _ClientMock([_ReponseLLM(_rapport_json_valide(3))])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    texte = rendu_texte_rapport(rapport)
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    assert detections == [], (
        f"Mock LLM clean ne doit produire aucune hallucination. Trouvé : {detections}"
    )


def test_anti_hallucination_pipeline_brief_clean(config_cabinet_cgp):
    """Pipeline end-to-end : mock LLM clean → brief généré → aucune hallucination détectée."""
    client = _ClientMock([_ReponseLLM(_brief_json_valide(2))])
    brief = generer_brief_cabinet(
        config_cabinet_cgp, _reponses_typees(), NIVEAU_CHAUD, _visiteur(), client=client
    )
    texte = rendu_texte_brief(brief)
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    assert detections == []


def test_anti_hallucination_pipeline_rapport_polluant_attrape(config_cabinet_cgp):
    """Pipeline end-to-end : mock LLM qui POLLUE → la détection attrape via le rendu texte."""
    polluant = json.dumps(
        {
            "diagnostic": "Votre vente immobilière récente change la donne.",
            "axes_attention": [
                {"titre": f"Axe {i}", "explication": "Texte d'axe."}
                for i in range(1, 4)
            ],
        }
    )
    client = _ClientMock([_ReponseLLM(polluant)])
    rapport = generer_rapport_visiteur(config_cabinet_cgp, _reponses_typees(), client=client)
    texte = rendu_texte_rapport(rapport)
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    assert any("vente immobilière" in d.lower() for d in detections), (
        f"Hallucination 'Vente immobilière' aurait dû être attrapée. Trouvé : {detections}"
    )


def test_anti_hallucination_couvre_plusieurs_questions(config_cabinet_cgp):
    """La détection parcourt bien toutes les questions choix_unique et choix_multiple,
    pas seulement la première qui matche."""
    # Texte qui contient des libellés non choisis appartenant à 3 questions différentes :
    # Q1 ("35-44 ans"), Q6 ("PEA ou compte-titres"), Q7 ("Préparer ma retraite").
    texte = (
        "À 35-44 ans, votre PEA ou compte-titres et l'horizon "
        "Préparer ma retraite ouvrent des perspectives."
    )
    detections = verifier_aucune_donnee_inventee(texte, config_cabinet_cgp, _reponses_typees())
    # On extrait les codes de question (préfixe avant ":") — au moins 3 questions distinctes.
    questions_detectees = {d.split(":")[0] for d in detections}
    assert len(questions_detectees) >= 3, (
        f"≥3 questions distinctes attendues, trouvé {len(questions_detectees)}. "
        f"Détections : {detections}"
    )
    assert {"q1", "q6", "q7"}.issubset(questions_detectees), (
        f"Q1, Q6 et Q7 doivent toutes être détectées. Trouvé : {questions_detectees}"
    )
