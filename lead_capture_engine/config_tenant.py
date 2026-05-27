"""Chargement et validation d'un fichier YAML de configuration tenant."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .models import (
    BrandingTenant,
    ConfigTenant,
    Meta,
    Option,
    ParametresScoring,
    Question,
    RegleCritere,
    TemplateBrief,
    TemplateRapport,
    Verification,
)

TYPES_QUESTION_VALIDES = ("choix_unique", "choix_multiple", "texte_libre")


class ConfigTenantInvalide(ValueError):
    """Levée quand un fichier de configuration tenant est invalide."""


def charger_config(path: str | Path) -> ConfigTenant:
    """Charge et valide un fichier YAML décrivant un tenant.

    Lève ConfigTenantInvalide avec un message explicite si :
      - le fichier est introuvable ou mal formé ;
      - une section requise est manquante ou mal typée ;
      - les paramètres de scoring référencent une question ou une option inexistante.
    """
    chemin = Path(path)
    if not chemin.is_file():
        raise ConfigTenantInvalide(f"Fichier introuvable : {chemin}")
    with chemin.open("r", encoding="utf-8") as f:
        try:
            data = yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise ConfigTenantInvalide(f"YAML mal formé : {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigTenantInvalide("La racine du YAML doit être un mapping.")

    meta = _parser_meta(data.get("meta"))
    branding = _parser_branding(data.get("branding"))
    questions = _parser_questions(data.get("questions"))
    parametres_scoring = _parser_parametres_scoring(
        data.get("parametres_scoring"), questions
    )
    template_rapport = _parser_template_rapport(data.get("template_rapport"))
    template_brief = _parser_template_brief(data.get("template_brief"))

    return ConfigTenant(
        meta=meta,
        branding=branding,
        questions=questions,
        parametres_scoring=parametres_scoring,
        template_rapport=template_rapport,
        template_brief=template_brief,
    )


def _exiger_str(valeur: Any, cle: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ConfigTenantInvalide(f"Champ '{cle}' : chaîne non vide attendue.")
    return valeur


def _exiger_int_positif(valeur: Any, cle: str, *, minimum: int) -> int:
    if not isinstance(valeur, int) or isinstance(valeur, bool) or valeur < minimum:
        raise ConfigTenantInvalide(f"Champ '{cle}' : entier >= {minimum} attendu.")
    return valeur


def _parser_meta(brut: Any) -> Meta:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide("Section 'meta' manquante ou mal formée.")
    return Meta(
        slug=_exiger_str(brut.get("slug"), "meta.slug"),
        public_cible=_exiger_str(brut.get("public_cible"), "meta.public_cible"),
    )


def _parser_branding(brut: Any) -> BrandingTenant:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide("Section 'branding' manquante ou mal formée.")
    calendly = brut.get("calendly_url")
    if calendly is not None and (not isinstance(calendly, str) or not calendly.strip()):
        raise ConfigTenantInvalide(
            "branding.calendly_url : chaîne non vide attendue (ou absente)."
        )
    return BrandingTenant(
        nom_cabinet=_exiger_str(brut.get("nom_cabinet"), "branding.nom_cabinet"),
        baseline=_exiger_str(brut.get("baseline"), "branding.baseline"),
        accroche=_exiger_str(brut.get("accroche"), "branding.accroche"),
        email_cabinet_dest=_exiger_str(
            brut.get("email_cabinet_dest"), "branding.email_cabinet_dest"
        ),
        calendly_url=calendly,
    )


def _parser_questions(brut: Any) -> tuple[Question, ...]:
    if not isinstance(brut, list) or not brut:
        raise ConfigTenantInvalide("Section 'questions' : liste non vide requise.")
    questions: list[Question] = []
    codes: set[str] = set()
    for i, item in enumerate(brut):
        if not isinstance(item, dict):
            raise ConfigTenantInvalide(f"questions[{i}] : mapping attendu.")
        code = _exiger_str(item.get("code"), f"questions[{i}].code")
        if code in codes:
            raise ConfigTenantInvalide(f"questions[{i}].code dupliqué : '{code}'.")
        codes.add(code)
        enonce = _exiger_str(item.get("enonce"), f"questions[{i}].enonce")
        type_brut = item.get("type")
        if type_brut not in TYPES_QUESTION_VALIDES:
            raise ConfigTenantInvalide(
                f"questions[{i}].type : valeur attendue parmi {TYPES_QUESTION_VALIDES}, "
                f"reçu '{type_brut}'."
            )
        obligatoire = item.get("obligatoire", True)
        if not isinstance(obligatoire, bool):
            raise ConfigTenantInvalide(
                f"questions[{i}].obligatoire : booléen attendu."
            )
        multi = item.get("multi", type_brut == "choix_multiple")
        if not isinstance(multi, bool):
            raise ConfigTenantInvalide(f"questions[{i}].multi : booléen attendu.")
        if type_brut == "choix_multiple":
            multi = True

        if type_brut == "texte_libre":
            options: tuple[Option, ...] = ()
            max_chars = item.get("max_chars")
            if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars <= 0:
                raise ConfigTenantInvalide(
                    f"questions[{i}].max_chars : entier > 0 requis pour type texte_libre."
                )
        else:
            options = _parser_options(item.get("options"), index_question=i)
            max_chars = item.get("max_chars")
            if max_chars is not None:
                raise ConfigTenantInvalide(
                    f"questions[{i}].max_chars : interdit hors type texte_libre."
                )

        questions.append(
            Question(
                code=code,
                enonce=enonce,
                type=type_brut,
                options=options,
                obligatoire=obligatoire,
                multi=multi,
                max_chars=max_chars,
            )
        )
    return tuple(questions)


def _parser_options(brut: Any, *, index_question: int) -> tuple[Option, ...]:
    if not isinstance(brut, list) or len(brut) < 2:
        raise ConfigTenantInvalide(
            f"questions[{index_question}].options : au moins 2 options requises."
        )
    codes: set[str] = set()
    options: list[Option] = []
    for j, opt in enumerate(brut):
        if not isinstance(opt, dict):
            raise ConfigTenantInvalide(
                f"questions[{index_question}].options[{j}] : mapping attendu."
            )
        code = _exiger_str(
            opt.get("code"), f"questions[{index_question}].options[{j}].code"
        )
        if code in codes:
            raise ConfigTenantInvalide(
                f"questions[{index_question}].options[{j}].code dupliqué : '{code}'."
            )
        codes.add(code)
        libelle = _exiger_str(
            opt.get("libelle"), f"questions[{index_question}].options[{j}].libelle"
        )
        options.append(Option(code=code, libelle=libelle))
    return tuple(options)


def _parser_parametres_scoring(
    brut: Any, questions: tuple[Question, ...]
) -> ParametresScoring:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide(
            "Section 'parametres_scoring' manquante ou mal formée."
        )
    return ParametresScoring(
        critere_1=_parser_regle_critere(
            brut.get("critere_1"), "critere_1", questions, autorise_info_manquante=True
        ),
        critere_2=_parser_regle_critere(
            brut.get("critere_2"), "critere_2", questions, autorise_info_manquante=False
        ),
        critere_3=_parser_regle_critere(
            brut.get("critere_3"), "critere_3", questions, autorise_info_manquante=False
        ),
    )


def _parser_regle_critere(
    brut: Any,
    cle: str,
    questions: tuple[Question, ...],
    *,
    autorise_info_manquante: bool,
) -> RegleCritere:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide(
            f"parametres_scoring.{cle} : mapping requis."
        )
    verifs_brut = brut.get("verifications")
    if not isinstance(verifs_brut, list) or not verifs_brut:
        raise ConfigTenantInvalide(
            f"parametres_scoring.{cle}.verifications : liste non vide requise."
        )
    verifications: list[Verification] = []
    for k, v in enumerate(verifs_brut):
        verifications.append(
            _parser_verification(v, f"parametres_scoring.{cle}.verifications[{k}]", questions)
        )

    info_manquante: Verification | None = None
    if "info_manquante" in brut and brut["info_manquante"] is not None:
        if not autorise_info_manquante:
            raise ConfigTenantInvalide(
                f"parametres_scoring.{cle}.info_manquante : "
                "non autorisé pour ce critère."
            )
        info_manquante = _parser_info_manquante(
            brut["info_manquante"],
            f"parametres_scoring.{cle}.info_manquante",
            questions,
        )
    return RegleCritere(
        verifications=tuple(verifications),
        info_manquante=info_manquante,
    )


def _parser_verification(
    brut: Any, cle: str, questions: tuple[Question, ...]
) -> Verification:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide(f"{cle} : mapping attendu.")
    question_code = _exiger_str(brut.get("question_code"), f"{cle}.question_code")
    question = _resoudre_question(question_code, questions, cle)
    valeurs_brut = brut.get("valeurs_attendues")
    if not isinstance(valeurs_brut, list) or not valeurs_brut:
        raise ConfigTenantInvalide(f"{cle}.valeurs_attendues : liste non vide attendue.")
    valeurs: list[str] = []
    codes_options = {o.code for o in question.options}
    for v in valeurs_brut:
        if not isinstance(v, str):
            raise ConfigTenantInvalide(f"{cle}.valeurs_attendues : chaînes attendues.")
        if codes_options and v not in codes_options:
            raise ConfigTenantInvalide(
                f"{cle}.valeurs_attendues : code '{v}' "
                f"absent des options de la question '{question_code}'."
            )
        valeurs.append(v)
    return Verification(question_code=question_code, valeurs_attendues=tuple(valeurs))


def _parser_info_manquante(
    brut: Any, cle: str, questions: tuple[Question, ...]
) -> Verification:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide(f"{cle} : mapping attendu.")
    question_code = _exiger_str(brut.get("question_code"), f"{cle}.question_code")
    question = _resoudre_question(question_code, questions, cle)
    valeur = brut.get("valeur")
    if not isinstance(valeur, str) or not valeur:
        raise ConfigTenantInvalide(f"{cle}.valeur : chaîne non vide attendue.")
    codes_options = {o.code for o in question.options}
    if codes_options and valeur not in codes_options:
        raise ConfigTenantInvalide(
            f"{cle}.valeur : code '{valeur}' absent des options de la question "
            f"'{question_code}'."
        )
    return Verification(question_code=question_code, valeurs_attendues=(valeur,))


def _resoudre_question(
    question_code: str, questions: tuple[Question, ...], cle: str
) -> Question:
    for q in questions:
        if q.code == question_code:
            return q
    raise ConfigTenantInvalide(
        f"{cle} : question '{question_code}' inexistante dans la liste des questions."
    )


def _parser_template_rapport(brut: Any) -> TemplateRapport:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide("Section 'template_rapport' manquante ou mal formée.")
    return TemplateRapport(
        format_diagnostic=_exiger_str(
            brut.get("format_diagnostic"), "template_rapport.format_diagnostic"
        ),
        nb_axes_attention=_exiger_int_positif(
            brut.get("nb_axes_attention"),
            "template_rapport.nb_axes_attention",
            minimum=1,
        ),
        invitation=_exiger_str(brut.get("invitation"), "template_rapport.invitation"),
    )


def _parser_template_brief(brut: Any) -> TemplateBrief:
    if not isinstance(brut, dict):
        raise ConfigTenantInvalide("Section 'template_brief' manquante ou mal formée.")
    return TemplateBrief(
        nb_angles_entree=_exiger_int_positif(
            brut.get("nb_angles_entree"),
            "template_brief.nb_angles_entree",
            minimum=1,
        ),
    )
