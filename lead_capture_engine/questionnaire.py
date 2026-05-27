"""Accès aux questions et validation des réponses + du visiteur."""
from __future__ import annotations

import re
from collections.abc import Sequence

from .models import ConfigTenant, Question, Reponse, Visiteur

# Regex email basique : "<truc>@<truc>.<ext≥2>" — pas d'ambition RFC complète.
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[A-Za-z]{2,}$")


class ReponsesInvalides(ValueError):
    """Levée quand un jeu de réponses ou un visiteur ne respecte pas le contrat."""


def lister_questions(config: ConfigTenant) -> tuple[Question, ...]:
    return config.questions


def get_question(config: ConfigTenant, code: str) -> Question:
    for q in config.questions:
        if q.code == code:
            return q
    raise KeyError(code)


def valider_reponses(
    config: ConfigTenant,
    reponses: Sequence[Reponse],
    visiteur: Visiteur,
) -> None:
    """Valide visiteur (email + consentement) puis les réponses au questionnaire.

    Lève ReponsesInvalides avec un message explicite à la première erreur rencontrée :
      - email visiteur invalide ;
      - consentement RGPD absent ;
      - réponse à une question inconnue ;
      - réponse dupliquée ;
      - question obligatoire sans réponse ;
      - valeur d'option inconnue ;
      - tuple vide pour une question multi-choix obligatoire ;
      - texte_libre dépassant max_chars (règle Q8 gravée à 500).
    """
    _valider_visiteur(visiteur)

    questions_par_code = {q.code: q for q in config.questions}
    vues: set[str] = set()
    reponses_par_code: dict[str, Reponse] = {}

    for r in reponses:
        if r.question_code not in questions_par_code:
            raise ReponsesInvalides(
                f"Réponse pour question inconnue : '{r.question_code}'."
            )
        if r.question_code in vues:
            raise ReponsesInvalides(
                f"Réponse dupliquée pour la question '{r.question_code}'."
            )
        vues.add(r.question_code)
        reponses_par_code[r.question_code] = r

    for code, question in questions_par_code.items():
        if code in reponses_par_code:
            _valider_reponse_pour_question(question, reponses_par_code[code])
        elif question.obligatoire:
            raise ReponsesInvalides(
                f"Question obligatoire sans réponse : '{code}'."
            )


def _valider_visiteur(visiteur: Visiteur) -> None:
    if not visiteur.email or not _EMAIL_RE.match(visiteur.email):
        raise ReponsesInvalides(
            f"Visiteur : email invalide ('{visiteur.email}')."
        )
    if not visiteur.consentement_rgpd_donne_le or not visiteur.consentement_rgpd_donne_le.strip():
        raise ReponsesInvalides(
            "Visiteur : consentement RGPD obligatoire (champ vide)."
        )


def _valider_reponse_pour_question(question: Question, reponse: Reponse) -> None:
    if question.type == "choix_unique":
        if not isinstance(reponse.valeur, str):
            raise ReponsesInvalides(
                f"Question '{question.code}' (choix_unique) : str attendu, "
                f"reçu {type(reponse.valeur).__name__}."
            )
        if question.obligatoire and not reponse.valeur:
            raise ReponsesInvalides(
                f"Question '{question.code}' obligatoire sans réponse."
            )
        if reponse.valeur and reponse.valeur not in {o.code for o in question.options}:
            raise ReponsesInvalides(
                f"Question '{question.code}' : code option inconnu '{reponse.valeur}'."
            )

    elif question.type == "choix_multiple":
        if not isinstance(reponse.valeur, tuple):
            raise ReponsesInvalides(
                f"Question '{question.code}' (choix_multiple) : tuple attendu, "
                f"reçu {type(reponse.valeur).__name__}."
            )
        if question.obligatoire and not reponse.valeur:
            raise ReponsesInvalides(
                f"Question '{question.code}' obligatoire sans réponse (tuple vide)."
            )
        codes_options = {o.code for o in question.options}
        for v in reponse.valeur:
            if v not in codes_options:
                raise ReponsesInvalides(
                    f"Question '{question.code}' : code option inconnu '{v}'."
                )

    elif question.type == "texte_libre":
        if not isinstance(reponse.valeur, str):
            raise ReponsesInvalides(
                f"Question '{question.code}' (texte_libre) : str attendu, "
                f"reçu {type(reponse.valeur).__name__}."
            )
        if question.obligatoire and not reponse.valeur.strip():
            raise ReponsesInvalides(
                f"Question '{question.code}' obligatoire sans réponse (texte vide)."
            )
        if question.max_chars is not None and len(reponse.valeur) > question.max_chars:
            raise ReponsesInvalides(
                f"Question '{question.code}' : texte dépasse max_chars "
                f"({len(reponse.valeur)} > {question.max_chars})."
            )
