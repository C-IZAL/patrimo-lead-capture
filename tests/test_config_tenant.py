"""Tests des règles de validation génériques du chargeur de configuration tenant."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from lead_capture_engine import ConfigTenantInvalide, charger_config


def _config_minimale() -> dict:
    """Configuration valide minimale réutilisée dans les tests d'invalidité."""
    return {
        "meta": {"slug": "test", "public_cible": "particuliers test"},
        "branding": {
            "nom_cabinet": "Test Cabinet",
            "baseline": "Baseline test",
            "accroche": "Accroche test",
            "email_cabinet_dest": "dest@example.com",
        },
        "questions": [
            {
                "code": "q1",
                "enonce": "Question 1 ?",
                "type": "choix_unique",
                "obligatoire": True,
                "options": [
                    {"code": "a", "libelle": "Option A"},
                    {"code": "b", "libelle": "Option B"},
                ],
            },
        ],
        "parametres_scoring": {
            "critere_1": {
                "verifications": [
                    {"question_code": "q1", "valeurs_attendues": ["a"]},
                ],
                "info_manquante": {"question_code": "q1", "valeur": "b"},
            },
            "critere_2": {
                "verifications": [
                    {"question_code": "q1", "valeurs_attendues": ["a"]},
                ],
            },
            "critere_3": {
                "verifications": [
                    {"question_code": "q1", "valeurs_attendues": ["a"]},
                ],
            },
        },
        "template_rapport": {
            "format_diagnostic": "2 phrases",
            "nb_axes_attention": 3,
            "invitation": "Prenez rendez-vous.",
        },
        "template_brief": {
            "nb_angles_entree": 2,
        },
    }


def _ecrire(tmp_path: Path, data: dict) -> Path:
    chemin = tmp_path / "config.yaml"
    chemin.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    return chemin


def test_config_minimale_valide(tmp_path):
    config = charger_config(_ecrire(tmp_path, _config_minimale()))
    assert config.meta.slug == "test"
    assert config.branding.nom_cabinet == "Test Cabinet"
    assert config.branding.calendly_url is None  # optionnel
    assert len(config.questions) == 1
    assert config.template_rapport.nb_axes_attention == 3
    assert config.template_brief.nb_angles_entree == 2


def test_branding_calendly_optionnel_lu_si_present(tmp_path):
    data = _config_minimale()
    data["branding"]["calendly_url"] = "https://calendly.com/test"
    config = charger_config(_ecrire(tmp_path, data))
    assert config.branding.calendly_url == "https://calendly.com/test"


def test_fichier_introuvable(tmp_path):
    with pytest.raises(ConfigTenantInvalide, match="introuvable"):
        charger_config(tmp_path / "absent.yaml")


def test_yaml_casse(tmp_path):
    chemin = tmp_path / "c.yaml"
    chemin.write_text("not: [valid yaml\n  - bad", encoding="utf-8")
    with pytest.raises(ConfigTenantInvalide, match="YAML"):
        charger_config(chemin)


def test_racine_non_mapping(tmp_path):
    chemin = tmp_path / "c.yaml"
    chemin.write_text("- juste une liste\n", encoding="utf-8")
    with pytest.raises(ConfigTenantInvalide, match="mapping"):
        charger_config(chemin)


def test_meta_slug_manquant(tmp_path):
    data = _config_minimale()
    data["meta"]["slug"] = ""
    with pytest.raises(ConfigTenantInvalide, match="meta.slug"):
        charger_config(_ecrire(tmp_path, data))


def test_meta_public_cible_manquant(tmp_path):
    data = _config_minimale()
    del data["meta"]["public_cible"]
    with pytest.raises(ConfigTenantInvalide, match="public_cible"):
        charger_config(_ecrire(tmp_path, data))


def test_branding_nom_cabinet_manquant(tmp_path):
    data = _config_minimale()
    data["branding"]["nom_cabinet"] = ""
    with pytest.raises(ConfigTenantInvalide, match="nom_cabinet"):
        charger_config(_ecrire(tmp_path, data))


def test_branding_email_dest_manquant(tmp_path):
    data = _config_minimale()
    del data["branding"]["email_cabinet_dest"]
    with pytest.raises(ConfigTenantInvalide, match="email_cabinet_dest"):
        charger_config(_ecrire(tmp_path, data))


def test_questions_liste_vide(tmp_path):
    data = _config_minimale()
    data["questions"] = []
    with pytest.raises(ConfigTenantInvalide, match="questions"):
        charger_config(_ecrire(tmp_path, data))


def test_questions_code_duplique(tmp_path):
    data = _config_minimale()
    data["questions"].append(dict(data["questions"][0]))
    with pytest.raises(ConfigTenantInvalide, match="dupliqué"):
        charger_config(_ecrire(tmp_path, data))


def test_question_type_inconnu(tmp_path):
    data = _config_minimale()
    data["questions"][0]["type"] = "checkbox_pourri"
    with pytest.raises(ConfigTenantInvalide, match="type"):
        charger_config(_ecrire(tmp_path, data))


def test_question_choix_unique_moins_de_2_options(tmp_path):
    data = _config_minimale()
    data["questions"][0]["options"] = [{"code": "a", "libelle": "Seule"}]
    with pytest.raises(ConfigTenantInvalide, match="au moins 2 options"):
        charger_config(_ecrire(tmp_path, data))


def test_question_options_codes_dupliques(tmp_path):
    data = _config_minimale()
    data["questions"][0]["options"].append({"code": "a", "libelle": "Doublon"})
    with pytest.raises(ConfigTenantInvalide, match="dupliqué"):
        charger_config(_ecrire(tmp_path, data))


def test_question_texte_libre_sans_max_chars(tmp_path):
    data = _config_minimale()
    data["questions"].append(
        {
            "code": "q_libre",
            "enonce": "Texte ?",
            "type": "texte_libre",
            "obligatoire": False,
        }
    )
    with pytest.raises(ConfigTenantInvalide, match="max_chars"):
        charger_config(_ecrire(tmp_path, data))


def test_question_texte_libre_max_chars_valide(tmp_path):
    data = _config_minimale()
    data["questions"].append(
        {
            "code": "q_libre",
            "enonce": "Texte ?",
            "type": "texte_libre",
            "obligatoire": False,
            "max_chars": 500,
        }
    )
    config = charger_config(_ecrire(tmp_path, data))
    q_libre = next(q for q in config.questions if q.code == "q_libre")
    assert q_libre.max_chars == 500
    assert q_libre.options == ()


def test_question_texte_libre_max_chars_zero_invalide(tmp_path):
    data = _config_minimale()
    data["questions"].append(
        {
            "code": "q_libre",
            "enonce": "Texte ?",
            "type": "texte_libre",
            "obligatoire": False,
            "max_chars": 0,
        }
    )
    with pytest.raises(ConfigTenantInvalide, match="max_chars"):
        charger_config(_ecrire(tmp_path, data))


def test_parametres_scoring_reference_question_inconnue(tmp_path):
    data = _config_minimale()
    data["parametres_scoring"]["critere_2"]["verifications"][0]["question_code"] = "q999"
    with pytest.raises(ConfigTenantInvalide, match="q999"):
        charger_config(_ecrire(tmp_path, data))


def test_parametres_scoring_reference_option_orpheline(tmp_path):
    data = _config_minimale()
    data["parametres_scoring"]["critere_1"]["verifications"][0]["valeurs_attendues"] = ["pas_dans_options"]
    with pytest.raises(ConfigTenantInvalide, match="pas_dans_options"):
        charger_config(_ecrire(tmp_path, data))


def test_parametres_scoring_info_manquante_option_orpheline(tmp_path):
    data = _config_minimale()
    data["parametres_scoring"]["critere_1"]["info_manquante"]["valeur"] = "n_existe_pas"
    with pytest.raises(ConfigTenantInvalide, match="n_existe_pas"):
        charger_config(_ecrire(tmp_path, data))


def test_parametres_scoring_critere_manquant(tmp_path):
    data = _config_minimale()
    del data["parametres_scoring"]["critere_3"]
    with pytest.raises(ConfigTenantInvalide, match="critere_3"):
        charger_config(_ecrire(tmp_path, data))


def test_template_rapport_nb_axes_zero(tmp_path):
    data = _config_minimale()
    data["template_rapport"]["nb_axes_attention"] = 0
    with pytest.raises(ConfigTenantInvalide, match="nb_axes_attention"):
        charger_config(_ecrire(tmp_path, data))


def test_template_brief_nb_angles_zero(tmp_path):
    data = _config_minimale()
    data["template_brief"]["nb_angles_entree"] = 0
    with pytest.raises(ConfigTenantInvalide, match="nb_angles_entree"):
        charger_config(_ecrire(tmp_path, data))
