"""Sanity-check de l'instance tenants/cabinet-cgp.yaml.

Garantit que le YAML pilote reste fidèle aux décisions actées dans le journal C3 :
10 questions, codes attendus, garde-fou AMF-4 (pas de question profil investisseur),
paramètres de scoring résolvant vers les bonnes questions.
"""
from __future__ import annotations


def test_meta(config_cabinet_cgp):
    assert config_cabinet_cgp.meta.slug == "cabinet-cgp"
    assert config_cabinet_cgp.meta.public_cible


def test_branding_minimal(config_cabinet_cgp):
    b = config_cabinet_cgp.branding
    assert b.nom_cabinet == "Cabinet CGP"
    assert b.baseline and b.accroche
    assert "@" in b.email_cabinet_dest
    # calendly_url renseigné au commit 5 (fallback mailto sinon).
    assert b.calendly_url and b.calendly_url.startswith("https://")


def test_dix_questions_codees_q1_a_q10(config_cabinet_cgp):
    codes = [q.code for q in config_cabinet_cgp.questions]
    assert codes == [f"q{i}" for i in range(1, 11)]


def test_q3_et_q6_sont_choix_multiple(config_cabinet_cgp):
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    assert par_code["q3"].type == "choix_multiple"
    assert par_code["q3"].multi is True
    assert par_code["q6"].type == "choix_multiple"
    assert par_code["q6"].multi is True


def test_q8_est_texte_libre_optionnel_max_500(config_cabinet_cgp):
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    q8 = par_code["q8"]
    assert q8.type == "texte_libre"
    assert q8.obligatoire is False
    assert q8.max_chars == 500
    assert q8.options == ()


def test_q5_a_option_prefere_pas_repondre(config_cabinet_cgp):
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    codes_q5 = {o.code for o in par_code["q5"].options}
    assert "prefere_pas_repondre" in codes_q5


def test_q7_ne_propose_pas_optimiser_fiscalite(config_cabinet_cgp):
    """Acté journal C3 : option "optimiser fiscalité" retirée (conformité AMF/éthique)."""
    par_code = {q.code: q for q in config_cabinet_cgp.questions}
    libelles_q7 = " ".join(o.libelle.lower() for o in par_code["q7"].options)
    assert "fiscal" not in libelles_q7


def test_critere_1_pointe_vers_q5_avec_info_manquante(config_cabinet_cgp):
    c1 = config_cabinet_cgp.parametres_scoring.critere_1
    assert all(v.question_code == "q5" for v in c1.verifications)
    assert c1.info_manquante is not None
    assert c1.info_manquante.question_code == "q5"
    assert c1.info_manquante.valeurs_attendues == ("prefere_pas_repondre",)


def test_critere_2_compose_q3_et_q4(config_cabinet_cgp):
    c2 = config_cabinet_cgp.parametres_scoring.critere_2
    questions_ref = {v.question_code for v in c2.verifications}
    assert questions_ref == {"q3", "q4"}
    assert c2.info_manquante is None


def test_critere_3_pointe_vers_q10(config_cabinet_cgp):
    c3 = config_cabinet_cgp.parametres_scoring.critere_3
    assert all(v.question_code == "q10" for v in c3.verifications)
    assert c3.info_manquante is None


def test_garde_fou_amf4_aucune_question_profil_investisseur(config_cabinet_cgp):
    """AMF-4 : aucune question sur le risque/rendement (éviterait conseil réglementé).

    Heuristique : on cherche les mots-clés "risque", "rendement", "volatilité",
    "appétence" dans les énoncés et libellés d'options.
    """
    interdits = ("risque", "rendement", "volatilité", "appétence", "tolérance")
    for q in config_cabinet_cgp.questions:
        contenu = q.enonce.lower() + " " + " ".join(o.libelle.lower() for o in q.options)
        for terme in interdits:
            assert terme not in contenu, (
                f"AMF-4 violé : question '{q.code}' contient le terme interdit "
                f"'{terme}' dans l'énoncé ou ses options."
            )


def test_templates_complets(config_cabinet_cgp):
    tr = config_cabinet_cgp.template_rapport
    tb = config_cabinet_cgp.template_brief
    assert tr.nb_axes_attention == 3
    assert tr.format_diagnostic
    assert tr.invitation
    assert tb.nb_angles_entree >= 1
