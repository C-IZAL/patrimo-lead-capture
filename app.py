"""Interface Streamlit du parcours lead capture.

Garde-fous critiques implémentés ici (en complément du moteur) :
  - UX-1 : le niveau de scoring (chaud/tiede/froid) n'est JAMAIS affiché au visiteur ;
  - RGPD : consentement explicite obligatoire, mention durée 12 mois ;
  - Q8-1 : max_chars=500 imposé côté front + back (engine) ;
  - Validation cumulative : toutes les erreurs collectées et présentées en une fois
    avec numérotation visible (Question 1..10) sans jargon Python ;
  - Mode dégradé : le rapport est toujours affiché, même si le brief LLM ou Resend
    échouent (lead persisté en SQLite avec statut ECHEC, replay via
    `python -m lead_capture_engine.replay_failed`).
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

from lead_capture_engine import (
    BriefInvalide,
    CleApiManquante,
    ConfigTenantInvalide,
    RapportInvalide,
    Reponse,
    ReponsesInvalides,
    Visiteur,
    charger_config,
    enregistrer_lead,
    evaluer,
    generer_brief_cabinet,
    generer_rapport_visiteur,
    get_anthropic_key,
    init_db,
    notifier_avec_persistence,
    rendre_html_brief,
    valider_reponses,
)
from lead_capture_engine.generator import rendu_texte_rapport

_RACINE = Path(__file__).parent
_CHEMIN_CONFIG = Path(os.environ.get("TENANT_CONFIG", _RACINE / "tenants" / "cabinet-cgp.yaml"))
_CHEMIN_DB = Path(os.environ.get("LEADS_DB", _RACINE / "data" / "leads.db"))


# ──────────────────────────────────────────────────────────────────────
# Initialisation (échoue tôt si config ou clé API manquante)
# ──────────────────────────────────────────────────────────────────────

st.set_page_config(page_title="Mini-bilan patrimonial", layout="centered")

# CSS modernisation — palette V3 conservée, sobriété renforcée.
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

      html, body, [class*="st-"], [class*="css-"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
      }

      .main .block-container {
        max-width: 760px;
        padding-top: 3rem;
        padding-bottom: 4rem;
      }

      h1 { font-size: 2.25rem; font-weight: 700; letter-spacing: -0.02em; }
      h2 { font-size: 1.5rem; font-weight: 600; color: #023E7D; }
      h3 {
        font-size: 1.2rem !important;
        font-weight: 600 !important;
        color: #001233 !important;
        margin-top: 0.5rem !important;
        margin-bottom: 0.75rem !important;
        line-height: 1.4 !important;
      }

      /* Espacement vertical entre chaque widget de question + séparateur subtil. */
      [data-testid="stForm"] [data-testid="stRadio"],
      [data-testid="stForm"] [data-testid="stMultiSelect"],
      [data-testid="stForm"] [data-testid="stTextArea"] {
        margin-bottom: 2rem;
        padding-bottom: 1.5rem;
        border-bottom: 1px solid #E7ECF2;
      }

      /* Focus visible sur les inputs (palette PATRIMO V3). */
      input:focus, textarea:focus, [data-baseweb="select"] [role="combobox"]:focus-within {
        border-color: #023E7D !important;
        box-shadow: 0 0 0 2px rgba(2, 62, 125, 0.15) !important;
      }

      /* Label des options légèrement plus petit que les énoncés H3. */
      [data-testid="stRadio"] label p,
      [data-testid="stMultiSelect"] label p,
      [data-testid="stTextArea"] label p {
        font-size: 0.95rem;
        color: #001233;
      }

      /* Bouton submit primaire — couleur PATRIMO V3 renforcée. */
      [data-testid="stForm"] button[kind="primary"] {
        background-color: #023E7D;
        font-weight: 600;
        padding: 0.7rem 1.5rem;
      }
      [data-testid="stForm"] button[kind="primary"]:hover {
        background-color: #001233;
      }

      /* Container axes d'attention — bordure douce. */
      [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: #E7ECF2 !important;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

try:
    config = charger_config(_CHEMIN_CONFIG)
except (ConfigTenantInvalide, FileNotFoundError) as exc:
    st.error(f"Configuration tenant invalide : {exc}")
    st.stop()

try:
    get_anthropic_key()
except CleApiManquante as exc:
    st.error(str(exc))
    st.stop()

init_db(_CHEMIN_DB)

branding = config.branding


# ──────────────────────────────────────────────────────────────────────
# Landing brandée (un sous-titre, un sous-texte — pas de duplication)
# ──────────────────────────────────────────────────────────────────────

st.title(branding.nom_cabinet)
st.subheader(branding.baseline)
st.caption(
    f"Mini-bilan en {len(config.questions)} questions — "
    "gratuit, sans engagement, résultat immédiat."
)

st.divider()


# ──────────────────────────────────────────────────────────────────────
# Helpers de rendu et de validation
# ──────────────────────────────────────────────────────────────────────

def _libelle_pour_code(question, code: str) -> str:
    return next(o.libelle for o in question.options if o.code == code)


def _rendre_question(question, position: int) -> str | tuple[str, ...] | None:
    """Rend une question avec son énoncé en H3 explicite au-dessus du widget.

    Le `label_visibility="collapsed"` masque le label natif du widget
    (qui serait rendu en petit par Streamlit) pour laisser le H3 dominer
    la hiérarchie typographique.
    """
    st.markdown(f"### Question {position} — {question.enonce}")
    if question.type == "choix_unique":
        return st.radio(
            label=question.enonce,
            options=[o.code for o in question.options],
            format_func=lambda c, q=question: _libelle_pour_code(q, c),
            key=question.code,
            index=None,
            label_visibility="collapsed",
        )
    if question.type == "choix_multiple":
        choisis = st.multiselect(
            label=question.enonce,
            options=[o.code for o in question.options],
            format_func=lambda c, q=question: _libelle_pour_code(q, c),
            key=question.code,
            label_visibility="collapsed",
            placeholder="Sélectionner une ou plusieurs options",
        )
        return tuple(choisis)
    # texte_libre
    aide = (
        f"Optionnel — max {question.max_chars} caractères"
        if not question.obligatoire
        else f"Max {question.max_chars} caractères"
    )
    st.caption(aide)
    return st.text_area(
        label=question.enonce,
        max_chars=question.max_chars,
        key=question.code,
        label_visibility="collapsed",
    )


def _construire_reponses(valeurs_brutes: dict) -> list[Reponse]:
    reponses: list[Reponse] = []
    for q in config.questions:
        v = valeurs_brutes.get(q.code)
        if q.type == "choix_unique":
            reponses.append(Reponse(q.code, v if isinstance(v, str) else ""))
        elif q.type == "choix_multiple":
            reponses.append(Reponse(q.code, tuple(v) if v else ()))
        else:  # texte_libre
            reponses.append(Reponse(q.code, v or ""))
    return reponses


def _collecter_erreurs_humaines(
    valeurs_brutes: dict, email: str, consentement: bool
) -> list[str]:
    """Collecte TOUTES les erreurs en une passe, avec messages user-friendly numérotés.

    Pas de code interne (q1, q2…) ni de jargon Python ("tuple vide") dans la sortie.
    Numérotation 1-indexée basée sur la position dans le parcours.
    """
    erreurs: list[str] = []
    for position, q in enumerate(config.questions, 1):
        v = valeurs_brutes.get(q.code)
        if q.type == "choix_unique" and q.obligatoire and not v:
            erreurs.append(f"répondre à la **Question {position}**")
        elif q.type == "choix_multiple" and q.obligatoire and not v:
            erreurs.append(
                f"sélectionner au moins une option pour la **Question {position}**"
            )
        elif q.type == "texte_libre":
            texte = (v or "").strip()
            if q.obligatoire and not texte:
                erreurs.append(f"répondre à la **Question {position}**")
            elif v and q.max_chars and len(v) > q.max_chars:
                erreurs.append(
                    f"raccourcir votre réponse à la **Question {position}** "
                    f"(max {q.max_chars} caractères)"
                )

    email_clean = (email or "").strip()
    if not email_clean:
        erreurs.append("renseigner votre **email**")
    elif "@" not in email_clean or "." not in email_clean.split("@", 1)[-1]:
        erreurs.append("vérifier le **format de votre email**")

    if not consentement:
        erreurs.append("cocher la case de **consentement RGPD**")

    return erreurs


# ──────────────────────────────────────────────────────────────────────
# Formulaire
# ──────────────────────────────────────────────────────────────────────

with st.form("parcours"):
    valeurs_brutes: dict[str, object] = {}
    for position, q in enumerate(config.questions, 1):
        valeurs_brutes[q.code] = _rendre_question(q, position)

    st.markdown("### Vos coordonnées")
    email_saisi = st.text_input(
        "Votre email",
        key="email_visiteur",
        placeholder="vous@exemple.com",
        label_visibility="collapsed",
    )
    consentement = st.checkbox(
        f"J'accepte que mes réponses et mon email soient transmis à "
        f"{branding.nom_cabinet} pour me proposer un échange. "
        f"Conservation maximale : 12 mois. Désinscription sur simple demande.",
        key="consentement_rgpd",
    )

    soumis = st.form_submit_button(
        "Voir mon mini-bilan",
        use_container_width=True,
        type="primary",
    )


# ──────────────────────────────────────────────────────────────────────
# Soumission : validation cumulative → pipeline → affichage rapport
# ──────────────────────────────────────────────────────────────────────

if soumis:
    erreurs = _collecter_erreurs_humaines(valeurs_brutes, email_saisi, consentement)
    if erreurs:
        bullets = "\n".join(f"- {e}" for e in erreurs)
        st.warning(f"**Avant de valider, merci de :**\n\n{bullets}")
        st.stop()

    reponses = _construire_reponses(valeurs_brutes)
    visiteur = Visiteur(
        email=email_saisi.strip(),
        consentement_rgpd_donne_le=datetime.now(timezone.utc).isoformat(),
    )

    # Safety net back (en théorie redondant avec la validation front).
    try:
        valider_reponses(config, reponses, visiteur)
    except ReponsesInvalides:
        st.error(
            "Une vérification interne a échoué. Merci de réessayer ou de contacter "
            f"{branding.email_cabinet_dest} si le problème persiste."
        )
        st.stop()

    with st.spinner(
        "Génération de votre mini-bilan en cours… (≈30 secondes, merci de patienter)"
    ):
        # 1. Scoring déterministe — usage strictement interne, jamais affiché (UX-1).
        niveau = evaluer(config, reponses)

        # 2. Rapport visiteur (bloquant — si échec, message générique au visiteur).
        try:
            rapport = generer_rapport_visiteur(config, reponses)
        except (RapportInvalide, RuntimeError):
            st.error(
                "Une difficulté technique nous empêche de générer votre bilan "
                "à l'instant. Merci de réessayer dans quelques minutes."
            )
            st.stop()

        # 3. Brief cabinet (non bloquant pour le visiteur — on continue si échec).
        brief = None
        brief_html: str | None = None
        try:
            brief = generer_brief_cabinet(config, reponses, niveau, visiteur)
            brief_html = rendre_html_brief(brief, niveau, visiteur)
        except (BriefInvalide, RuntimeError):
            brief_html = None

        # 4. Persistance SQLite (toujours, même sans brief).
        lead_id = enregistrer_lead(
            _CHEMIN_DB,
            cree_le=datetime.now(timezone.utc).isoformat(),
            email_visiteur=visiteur.email,
            niveau=niveau,
            reponses=reponses,
            rapport_texte=rendu_texte_rapport(rapport),
            brief_texte=brief_html,
        )

        # 5. Notification cabinet (mode dégradé : ne lève jamais).
        if brief is not None:
            notifier_avec_persistence(
                _CHEMIN_DB, lead_id, brief, niveau, visiteur, config
            )

    # ── Affichage rapport visiteur ── NIVEAU JAMAIS MENTIONNÉ (UX-1)
    st.success("Votre mini-bilan est prêt.")
    st.markdown(rapport.diagnostic)

    st.subheader("Axes d'attention identifiés")
    for axe in rapport.axes_attention:
        with st.container(border=True):
            st.markdown(f"**{axe.titre}**")
            st.markdown(axe.explication)

    st.info(rapport.invitation)

    cta_url = branding.calendly_url or (
        f"mailto:{branding.email_cabinet_dest}"
        f"?subject=Demande%20de%20RDV%20-%20Mini-bilan%20{branding.nom_cabinet}"
    )
    st.link_button(
        f"Prendre rendez-vous avec {branding.nom_cabinet}",
        cta_url,
        use_container_width=True,
        type="primary",
    )

    st.divider()
    st.caption(f"_{rapport.disclaimer}_")
    st.caption(
        "Conservation des données : 12 mois maximum. "
        "Pour exercer vos droits RGPD, contactez "
        f"{branding.email_cabinet_dest}."
    )
