"""Génération du rapport visiteur et du brief cabinet via l'API Anthropic.

Parsing JSON tolérant (cascade 3 niveaux), 2 retries, validation structure stricte.
Disclaimer AMF gravé en champ sur Rapport et Brief (non négociable).

Helper anti-hallucination `verifier_aucune_donnee_inventee` exposé pour les tests
et l'observabilité — pas branché dans la pipeline runtime pour éviter de bloquer
le visiteur sur un faux positif.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterator, Sequence
from typing import Any

import anthropic

from .config import get_anthropic_key, get_anthropic_model
from .disclaimers import DISCLAIMER_AMF
from .models import (
    AngleEntree,
    AxeAttention,
    Brief,
    ConfigTenant,
    NiveauLead,
    Rapport,
    Reponse,
    Visiteur,
)
from .prompts import (
    construire_prompt_brief_cabinet,
    construire_prompt_rapport_visiteur,
)

_MAX_TOKENS = 1500
_TEMPERATURE = 0.3
_TENTATIVES_MAX = 2


class RapportInvalide(RuntimeError):
    """Levée quand la sortie LLM rapport n'est pas exploitable après retries."""


class BriefInvalide(RuntimeError):
    """Levée quand la sortie LLM brief n'est pas exploitable après retries."""


# ──────────────────────────────────────────────────────────────────────
# Fonctions principales
# ──────────────────────────────────────────────────────────────────────


def generer_rapport_visiteur(
    config: ConfigTenant,
    reponses: Sequence[Reponse],
    *,
    client: Any = None,
) -> Rapport:
    system, user = construire_prompt_rapport_visiteur(config, reponses)
    nb_axes = config.template_rapport.nb_axes_attention
    if client is None:
        client = anthropic.Anthropic(api_key=get_anthropic_key())

    derniere_erreur: Exception | None = None
    for _ in range(_TENTATIVES_MAX):
        response = client.messages.create(
            model=get_anthropic_model(),
            max_tokens=_MAX_TOKENS,
            temperature=_TEMPERATURE,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        try:
            texte = _extraire_texte(response, RapportInvalide)
            diagnostic, axes = _parser_corps_rapport(texte, nb_axes)
            return Rapport(
                diagnostic=diagnostic,
                axes_attention=axes,
                invitation=config.template_rapport.invitation,
                disclaimer=DISCLAIMER_AMF,
            )
        except RapportInvalide as exc:
            derniere_erreur = exc
    raise RapportInvalide(
        f"Échec après {_TENTATIVES_MAX} tentative(s) : {derniere_erreur}"
    )


def generer_brief_cabinet(
    config: ConfigTenant,
    reponses: Sequence[Reponse],
    niveau: NiveauLead,
    visiteur: Visiteur,
    *,
    client: Any = None,
) -> Brief:
    system, user = construire_prompt_brief_cabinet(config, reponses, niveau, visiteur)
    nb_angles = config.template_brief.nb_angles_entree
    if client is None:
        client = anthropic.Anthropic(api_key=get_anthropic_key())

    derniere_erreur: Exception | None = None
    for _ in range(_TENTATIVES_MAX):
        response = client.messages.create(
            model=get_anthropic_model(),
            max_tokens=_MAX_TOKENS,
            temperature=_TEMPERATURE,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        try:
            texte = _extraire_texte(response, BriefInvalide)
            resume, angles, points = _parser_corps_brief(texte, nb_angles)
            return Brief(
                resume_situation=resume,
                angles_entree=angles,
                points_attention=points,
                disclaimer=DISCLAIMER_AMF,
            )
        except BriefInvalide as exc:
            derniere_erreur = exc
    raise BriefInvalide(
        f"Échec après {_TENTATIVES_MAX} tentative(s) : {derniere_erreur}"
    )


# ──────────────────────────────────────────────────────────────────────
# Parsing tolérant
# ──────────────────────────────────────────────────────────────────────


def _extraire_texte(response: Any, exc_class: type) -> str:
    blocs = getattr(response, "content", None)
    if not blocs:
        raise exc_class("Réponse LLM sans contenu.")
    for bloc in blocs:
        if getattr(bloc, "type", None) == "text":
            return bloc.text
    raise exc_class("Aucun bloc texte dans la réponse LLM.")


def _extraire_json(brut: str, exc_class: type) -> dict:
    s = brut.strip()
    for tentative in _tentatives_parse(s):
        try:
            data = json.loads(tentative)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    apercu = s if len(s) <= 200 else s[:200] + "…"
    raise exc_class(f"Impossible d'extraire un objet JSON : {apercu}")


def _tentatives_parse(s: str) -> Iterator[str]:
    yield s
    match = re.search(r"```(?:json)?\s*(.*?)```", s, re.DOTALL)
    if match:
        yield match.group(1).strip()
    debut = s.find("{")
    fin = s.rfind("}")
    if debut != -1 and fin > debut:
        yield s[debut : fin + 1]


def _parser_corps_rapport(
    brut: str, nb_axes: int
) -> tuple[str, tuple[AxeAttention, ...]]:
    data = _extraire_json(brut, RapportInvalide)
    diagnostic = data.get("diagnostic")
    if not isinstance(diagnostic, str) or not diagnostic.strip():
        raise RapportInvalide("Champ 'diagnostic' manquant ou vide.")
    axes_brut = data.get("axes_attention")
    if not isinstance(axes_brut, list):
        raise RapportInvalide("Champ 'axes_attention' manquant ou non-liste.")
    if len(axes_brut) != nb_axes:
        raise RapportInvalide(
            f"axes_attention : {nb_axes} attendus, reçu {len(axes_brut)}."
        )
    axes: list[AxeAttention] = []
    for i, item in enumerate(axes_brut):
        if not isinstance(item, dict):
            raise RapportInvalide(f"axes_attention[{i}] : objet attendu.")
        titre = item.get("titre")
        explication = item.get("explication")
        for nom, valeur in (("titre", titre), ("explication", explication)):
            if not isinstance(valeur, str) or not valeur.strip():
                raise RapportInvalide(
                    f"axes_attention[{i}].{nom} : chaîne non vide attendue."
                )
        axes.append(AxeAttention(titre=titre, explication=explication))
    return diagnostic, tuple(axes)


def _parser_corps_brief(
    brut: str, nb_angles: int
) -> tuple[str, tuple[AngleEntree, ...], tuple[str, ...]]:
    data = _extraire_json(brut, BriefInvalide)
    resume = data.get("resume_situation")
    if not isinstance(resume, str) or not resume.strip():
        raise BriefInvalide("Champ 'resume_situation' manquant ou vide.")
    angles_brut = data.get("angles_entree")
    if not isinstance(angles_brut, list):
        raise BriefInvalide("Champ 'angles_entree' manquant ou non-liste.")
    if len(angles_brut) != nb_angles:
        raise BriefInvalide(
            f"angles_entree : {nb_angles} attendus, reçu {len(angles_brut)}."
        )
    angles: list[AngleEntree] = []
    for i, item in enumerate(angles_brut):
        if not isinstance(item, dict):
            raise BriefInvalide(f"angles_entree[{i}] : objet attendu.")
        titre = item.get("titre")
        pourquoi = item.get("pourquoi")
        for nom, valeur in (("titre", titre), ("pourquoi", pourquoi)):
            if not isinstance(valeur, str) or not valeur.strip():
                raise BriefInvalide(
                    f"angles_entree[{i}].{nom} : chaîne non vide attendue."
                )
        angles.append(AngleEntree(titre=titre, pourquoi=pourquoi))
    points_brut = data.get("points_attention", [])
    if not isinstance(points_brut, list):
        raise BriefInvalide("Champ 'points_attention' doit être une liste.")
    points: list[str] = []
    for i, p in enumerate(points_brut):
        if not isinstance(p, str) or not p.strip():
            raise BriefInvalide(f"points_attention[{i}] : chaîne non vide attendue.")
        points.append(p)
    return resume, tuple(angles), tuple(points)


# ──────────────────────────────────────────────────────────────────────
# Rendu texte (utilisé par les tests anti-hallucination + observabilité)
# ──────────────────────────────────────────────────────────────────────


def rendu_texte_rapport(rapport: Rapport) -> str:
    """Concatène tout le contenu textuel d'un Rapport (pour analyse anti-hallucination)."""
    parts = [rapport.diagnostic]
    for axe in rapport.axes_attention:
        parts.append(f"{axe.titre} — {axe.explication}")
    parts.append(rapport.invitation)
    parts.append(rapport.disclaimer)
    return "\n".join(parts)


def rendu_texte_brief(brief: Brief) -> str:
    """Concatène tout le contenu textuel d'un Brief (pour analyse anti-hallucination)."""
    parts = [brief.resume_situation]
    for angle in brief.angles_entree:
        parts.append(f"{angle.titre} — {angle.pourquoi}")
    parts.extend(brief.points_attention)
    parts.append(brief.disclaimer)
    return "\n".join(parts)


# ──────────────────────────────────────────────────────────────────────
# Anti-hallucination (ajustement #4)
# ──────────────────────────────────────────────────────────────────────


def verifier_aucune_donnee_inventee(
    texte: str,
    config: ConfigTenant,
    reponses: Sequence[Reponse],
) -> list[str]:
    """Détecte les libellés d'options NON CHOISIES présents dans le texte.

    Pour chaque question choix_unique/choix_multiple, on liste les options non
    sélectionnées par le visiteur et on cherche leur libellé exact (insensible
    à la casse) dans le texte. Toute occurrence = hallucination potentielle.

    Non branché dans la pipeline runtime (risque de faux positifs sur libellés
    génériques). Utilisé par les tests + dispo pour observabilité ad-hoc.
    """
    if not texte:
        return []
    texte_lower = texte.lower()
    reponses_par_code = {r.question_code: r for r in reponses}
    detections: list[str] = []
    for question in config.questions:
        if question.type == "texte_libre":
            continue
        reponse = reponses_par_code.get(question.code)
        codes_choisis: set[str] = set()
        if reponse is not None:
            if isinstance(reponse.valeur, str):
                codes_choisis.add(reponse.valeur)
            elif isinstance(reponse.valeur, tuple):
                codes_choisis.update(reponse.valeur)
        for option in question.options:
            if option.code in codes_choisis:
                continue
            if option.libelle.lower() in texte_lower:
                detections.append(f"{question.code}:{option.code} → {option.libelle!r}")
    return detections
