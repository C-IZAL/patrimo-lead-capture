"""Envoi du brief cabinet via Resend (API HTTP via httpx) + wrapper persistence.

Mode dégradé : envoyer_brief_cabinet retourne (bool, str|None) sans lever d'exception
au caller — le visiteur ne doit jamais voir une erreur d'envoi. Le statut va en SQLite
via notifier_avec_persistence, et replay_failed.py peut rejouer plus tard.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx

from .config import CleApiManquante, get_resend_key
from .models import Brief, ConfigTenant, NiveauLead, Visiteur
from .persistence import marquer_echec, marquer_envoye

_RESEND_URL = "https://api.resend.com/emails"
_FROM_SANDBOX = "onboarding@resend.dev"
_TIMEOUT_SECONDES = 8
_TENTATIVES_MAX = 2


def envoyer_brief_cabinet(
    brief: Brief,
    niveau: NiveauLead,
    visiteur: Visiteur,
    config: ConfigTenant,
    *,
    http: Any = None,
) -> tuple[bool, str | None]:
    """Envoie le brief au cabinet via Resend.

    Retourne (True, None) en succès, (False, "raison HTTP") en échec.
    Lève CleApiManquante si RESEND_API_KEY absent (config erreur — visible tôt).
    """
    sujet = _construire_sujet(niveau, visiteur, config)
    html = rendre_html_brief(brief, niveau, visiteur)
    return envoyer_html_au_cabinet(sujet, html, config, http=http)


def envoyer_html_au_cabinet(
    sujet: str,
    html: str,
    config: ConfigTenant,
    *,
    http: Any = None,
) -> tuple[bool, str | None]:
    """Bas niveau : envoie un HTML déjà rendu vers le destinataire du config.

    Utilisé directement par replay_failed (qui n'a plus le Brief structuré,
    seulement le HTML stocké en SQLite) et indirectement par envoyer_brief_cabinet.
    """
    cle = get_resend_key()
    destinataire = os.environ.get("CABINET_EMAIL_DEST") or config.branding.email_cabinet_dest
    payload = {
        "from": _FROM_SANDBOX,
        "to": [destinataire],
        "subject": sujet,
        "html": html,
    }
    headers = {"Authorization": f"Bearer {cle}"}
    client = http if http is not None else httpx.Client()

    derniere_erreur: str | None = None
    for _ in range(_TENTATIVES_MAX):
        try:
            response = client.post(
                _RESEND_URL,
                json=payload,
                headers=headers,
                timeout=_TIMEOUT_SECONDES,
            )
            if 200 <= response.status_code < 300:
                return True, None
            derniere_erreur = f"HTTP {response.status_code}: {response.text[:200]}"
        except httpx.TimeoutException as exc:
            derniere_erreur = f"Timeout après {_TIMEOUT_SECONDES}s : {exc}"
        except httpx.HTTPError as exc:
            derniere_erreur = f"HTTPError : {exc}"
    return False, derniere_erreur


def notifier_avec_persistence(
    db_path: str | Path,
    lead_id: int,
    brief: Brief,
    niveau: NiveauLead,
    visiteur: Visiteur,
    config: ConfigTenant,
    *,
    http: Any = None,
) -> None:
    """Wrapper qui appelle l'envoi puis met à jour le statut SQLite.

    Ne lève JAMAIS — contrat avec app.py (le visiteur ne doit voir aucune erreur d'envoi).
    Une clé Resend manquante est traitée comme un échec d'envoi normal (mode dégradé) :
    le lead est persisté en ECHEC avec l'erreur de config, et `replay_failed` pourra le
    rejouer une fois la clé en place.
    """
    try:
        ok, erreur = envoyer_brief_cabinet(brief, niveau, visiteur, config, http=http)
    except CleApiManquante as exc:
        ok, erreur = False, f"Config envoi : {exc}"
    if ok:
        marquer_envoye(db_path, lead_id)
    else:
        marquer_echec(db_path, lead_id, erreur or "Erreur inconnue")


# ──────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────


def _construire_sujet(niveau: NiveauLead, visiteur: Visiteur, config: ConfigTenant) -> str:
    return f"[Lead {niveau.libelle}] {visiteur.email} — {config.branding.nom_cabinet}"


def rendre_html_brief(brief: Brief, niveau: NiveauLead, visiteur: Visiteur) -> str:
    angles_html = "".join(
        f"<li><strong>{a.titre}</strong> : {a.pourquoi}</li>"
        for a in brief.angles_entree
    )
    points_html = (
        "<ul>" + "".join(f"<li>{p}</li>" for p in brief.points_attention) + "</ul>"
        if brief.points_attention
        else "<p><em>Aucun point d'attention identifié.</em></p>"
    )
    return (
        f"<h2>Niveau du lead : {niveau.libelle}</h2>"
        f"<p><strong>Email visiteur :</strong> {visiteur.email}</p>"
        f"<p><strong>Consentement RGPD donné le :</strong> "
        f"{visiteur.consentement_rgpd_donne_le}</p>"
        f"<h3>Résumé situation</h3>"
        f"<p>{brief.resume_situation}</p>"
        f"<h3>Angles d'entrée recommandés</h3>"
        f"<ul>{angles_html}</ul>"
        f"<h3>Points d'attention</h3>"
        f"{points_html}"
        f"<hr>"
        f"<p><em>{brief.disclaimer}</em></p>"
    )
