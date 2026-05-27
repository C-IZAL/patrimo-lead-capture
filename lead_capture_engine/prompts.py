"""Construction des prompts LLM — fonctions pures.

Garde-fous AMF gravés en dur dans le system prompt (non désactivables via YAML) :
  - DISCLAIMER_AMF cité textuellement ;
  - vocabulaire prudentiel imposé (instructions positives ET négatives) ;
  - interdiction explicite de nommer un produit financier (avec exemples) ;
  - réponses du visiteur recopiées verbatim dans le user prompt (anti-hallucination).
"""
from __future__ import annotations

from collections.abc import Sequence

from .disclaimers import DISCLAIMER_AMF, VOCABULAIRE_INTERDIT
from .models import ConfigTenant, NiveauLead, Reponse, Visiteur

_EXEMPLES_PRODUITS_INTERDITS = (
    "PEA",
    "Livret A",
    "assurance-vie nommée",
    "SCPI",
    "ETF",
    "fonds en euros",
)

_INSTRUCTIONS_PRUDENTIELLES_POSITIVES = (
    'Utilisez les expressions suivantes : "axes d\'attention", "questions à creuser".'
)


def construire_prompt_rapport_visiteur(
    config: ConfigTenant, reponses: Sequence[Reponse]
) -> tuple[str, str]:
    """Prompt pour le rapport rendu au visiteur. Le niveau de scoring n'est PAS injecté (UX-1)."""
    system = _construire_system_rapport(config)
    user = _construire_user_recap_reponses(config, reponses) + (
        "\n\nRédigez le rapport au format JSON demandé en respectant strictement les garde-fous. "
        "Appuyez-vous EXCLUSIVEMENT sur les réponses ci-dessus — n'inventez aucun fait, "
        "aucun chiffre, aucun événement non mentionné."
    )
    return system, user


def construire_prompt_brief_cabinet(
    config: ConfigTenant,
    reponses: Sequence[Reponse],
    niveau: NiveauLead,
    visiteur: Visiteur,
) -> tuple[str, str]:
    """Prompt pour le brief commercial envoyé au cabinet. Le niveau est passé pour orientation."""
    system = _construire_system_brief(config)
    user = (
        f"Niveau du lead : {niveau.libelle}\n"
        f"Email visiteur : {visiteur.email}\n"
        f"Consentement RGPD donné le : {visiteur.consentement_rgpd_donne_le}\n\n"
        + _construire_user_recap_reponses(config, reponses)
        + "\n\nRédigez le brief au format JSON demandé en respectant strictement les garde-fous. "
        "Appuyez-vous EXCLUSIVEMENT sur les réponses ci-dessus."
    )
    return system, user


# ──────────────────────────────────────────────────────────────────────
# System prompts
# ──────────────────────────────────────────────────────────────────────


def _construire_system_rapport(config: ConfigTenant) -> str:
    tr = config.template_rapport
    return (
        f"Vous êtes le rédacteur d'un mini-bilan personnalisé destiné à "
        f"{config.meta.public_cible}.\n"
        f"\n{_bloc_garde_fous_amf()}\n"
        f"\nFormat de diagnostic attendu : {tr.format_diagnostic}\n"
        f"\nFormat de sortie : un objet JSON pur, structure exacte ci-dessous, "
        f"sans aucune prose autour ni bloc markdown.\n"
        f"{{\n"
        f'  "diagnostic": "<texte du diagnostic>",\n'
        f'  "axes_attention": [\n'
        f'    {{"titre": "...", "explication": "..."}}\n'
        f"  ]\n"
        f"}}\n"
        f'La liste "axes_attention" doit contenir EXACTEMENT {tr.nb_axes_attention} éléments. '
        f"Chaque axe a un titre court et une explication factuelle ancrée sur les réponses. "
        f"NE générez PAS d'invitation ni de signature : elles seront ajoutées par le système."
    )


def _construire_system_brief(config: ConfigTenant) -> str:
    tb = config.template_brief
    return (
        "Vous êtes l'assistant qui rédige un brief commercial concis pour le dirigeant "
        "du cabinet destinataire. Le brief sert à préparer un premier rendez-vous : il "
        "résume la situation du visiteur, identifie des angles d'entrée à creuser, et "
        "signale des points d'attention.\n"
        f"\n{_bloc_garde_fous_amf()}\n"
        f"\nFormat de sortie : un objet JSON pur, structure exacte ci-dessous, "
        f"sans aucune prose autour ni bloc markdown.\n"
        f"{{\n"
        f'  "resume_situation": "<2-3 phrases factuelles>",\n'
        f'  "angles_entree": [\n'
        f'    {{"titre": "...", "pourquoi": "..."}}\n'
        f"  ],\n"
        f'  "points_attention": ["...", "..."]\n'
        f"}}\n"
        f'La liste "angles_entree" doit contenir EXACTEMENT {tb.nb_angles_entree} éléments. '
        f'La liste "points_attention" peut contenir 0 à 5 éléments factuels (signaux à clarifier '
        f"avant ou pendant le RDV)."
    )


# ──────────────────────────────────────────────────────────────────────
# Bloc garde-fous AMF — partagé entre rapport et brief
# ──────────────────────────────────────────────────────────────────────


def _bloc_garde_fous_amf() -> str:
    interdits = ", ".join(f'"{v}"' for v in VOCABULAIRE_INTERDIT)
    exemples_produits = ", ".join(_EXEMPLES_PRODUITS_INTERDITS)
    return (
        "GARDE-FOUS DE CONFORMITÉ (à respecter sans exception) :\n"
        f"1. Mentionnez en pied de votre rendu textuel (ou structure équivalente) : "
        f'"{DISCLAIMER_AMF}"\n'
        f"2. {_INSTRUCTIONS_PRUDENTIELLES_POSITIVES} "
        f"NE JAMAIS utiliser les expressions suivantes : {interdits}.\n"
        f"3. Ne JAMAIS recommander un produit financier nommé. Exemples interdits : "
        f"{exemples_produits}. Orientez exclusivement vers un échange direct avec le cabinet.\n"
        f"4. Vouvoyez systématiquement. Ton bienveillant, professionnel, factuel.\n"
        f"5. N'inventez AUCUNE donnée chiffrée, AUCUN événement, AUCUNE situation "
        f"non mentionnée explicitement par le visiteur dans ses réponses."
    )


# ──────────────────────────────────────────────────────────────────────
# User prompt — récap verbatim des réponses
# ──────────────────────────────────────────────────────────────────────


def _construire_user_recap_reponses(
    config: ConfigTenant, reponses: Sequence[Reponse]
) -> str:
    reponses_par_code = {r.question_code: r for r in reponses}
    lignes: list[str] = ["Réponses du visiteur (recopiées telles quelles) :"]
    for q in config.questions:
        reponse = reponses_par_code.get(q.code)
        lignes.append(f"\n- {q.enonce}")
        if reponse is None:
            lignes.append("    → (aucune réponse)")
            continue
        if q.type == "choix_unique":
            libelle = _libelle_option(q, reponse.valeur) if isinstance(reponse.valeur, str) else ""
            lignes.append(f"    → {libelle}" if libelle else "    → (aucune réponse)")
        elif q.type == "choix_multiple":
            valeurs = reponse.valeur if isinstance(reponse.valeur, tuple) else ()
            if not valeurs:
                lignes.append("    → (aucune réponse)")
            else:
                for v in valeurs:
                    lignes.append(f"    → {_libelle_option(q, v)}")
        elif q.type == "texte_libre":
            contenu = reponse.valeur if isinstance(reponse.valeur, str) else ""
            if contenu.strip():
                lignes.append(f'    → "{contenu}"')
            else:
                lignes.append("    → (aucune réponse)")
    return "\n".join(lignes)


def _libelle_option(question, code: str) -> str:
    for o in question.options:
        if o.code == code:
            return o.libelle
    return code  # fallback (ne devrait pas arriver si valider_reponses a tourné)
