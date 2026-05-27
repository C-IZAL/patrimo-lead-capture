"""Modèles de données du moteur de capture de leads (dataclasses immutables)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

TypeQuestion = Literal["choix_unique", "choix_multiple", "texte_libre"]
StatutEnvoi = Literal["EN_ATTENTE", "ENVOYE", "ECHEC"]


@dataclass(frozen=True)
class Meta:
    slug: str
    public_cible: str


@dataclass(frozen=True)
class BrandingTenant:
    nom_cabinet: str
    baseline: str
    accroche: str
    email_cabinet_dest: str
    calendly_url: str | None = None


@dataclass(frozen=True)
class Option:
    code: str
    libelle: str


@dataclass(frozen=True)
class Question:
    code: str
    enonce: str
    type: TypeQuestion
    options: tuple[Option, ...]  # vide pour texte_libre
    obligatoire: bool = True
    multi: bool = False
    max_chars: int | None = None  # défini uniquement pour texte_libre


@dataclass(frozen=True)
class Verification:
    """Règle élémentaire : la réponse à `question_code` doit appartenir à `valeurs_attendues`.

    Pour une question choix_multiple : critère vrai si intersection non vide.
    Pour une question choix_unique : critère vrai si la valeur appartient à l'ensemble.
    """

    question_code: str
    valeurs_attendues: tuple[str, ...]


@dataclass(frozen=True)
class RegleCritere:
    """Un critère de scoring composé de plusieurs vérifications (logique AND).

    Si `info_manquante` est définie et que la réponse correspondante match,
    le critère est évalué comme "info manquante" plutôt que VRAI ou FAUX.
    Réservé au critère principal du scoring (par convention, critere_1).
    """

    verifications: tuple[Verification, ...]
    info_manquante: Verification | None = None


@dataclass(frozen=True)
class ParametresScoring:
    """3 critères abstraits évalués par le moteur, sans connaître leur sens métier.

    critere_1 est le seul à pouvoir supporter le cas "info manquante" : sa présence
    plafonne le niveau à "tiede" même si les critères 2 et 3 sont vrais.
    """

    critere_1: RegleCritere
    critere_2: RegleCritere
    critere_3: RegleCritere


@dataclass(frozen=True)
class TemplateRapport:
    format_diagnostic: str
    nb_axes_attention: int
    invitation: str


@dataclass(frozen=True)
class TemplateBrief:
    nb_angles_entree: int


@dataclass(frozen=True)
class ConfigTenant:
    meta: Meta
    branding: BrandingTenant
    questions: tuple[Question, ...]
    parametres_scoring: ParametresScoring
    template_rapport: TemplateRapport
    template_brief: TemplateBrief


@dataclass(frozen=True)
class Reponse:
    """Une réponse à une question.

    - choix_unique : valeur = code de l'option (str)
    - choix_multiple : valeur = tuple de codes (peut être vide si optionnelle)
    - texte_libre : valeur = texte saisi (str, peut être vide si optionnelle)
    """

    question_code: str
    valeur: str | tuple[str, ...]


@dataclass(frozen=True)
class Visiteur:
    email: str
    consentement_rgpd_donne_le: str  # ISO 8601 datetime


@dataclass(frozen=True)
class NiveauLead:
    code: Literal["chaud", "tiede", "froid"]
    libelle: str


NIVEAU_CHAUD = NiveauLead(code="chaud", libelle="Chaud")
NIVEAU_TIEDE = NiveauLead(code="tiede", libelle="Tiède")
NIVEAU_FROID = NiveauLead(code="froid", libelle="Froid")


@dataclass(frozen=True)
class AxeAttention:
    titre: str
    explication: str


@dataclass(frozen=True)
class AngleEntree:
    titre: str
    pourquoi: str


@dataclass(frozen=True)
class Rapport:
    """Rapport rendu au visiteur. Le niveau de scoring n'apparaît jamais ici (UX-1)."""

    diagnostic: str
    axes_attention: tuple[AxeAttention, ...]
    invitation: str
    disclaimer: str  # gravé = DISCLAIMER_AMF


@dataclass(frozen=True)
class Brief:
    """Brief commercial envoyé au cabinet. Le niveau accompagne via le sujet du mail."""

    resume_situation: str
    angles_entree: tuple[AngleEntree, ...]
    points_attention: tuple[str, ...]
    disclaimer: str  # gravé = DISCLAIMER_AMF


@dataclass(frozen=True)
class LeadEchec:
    """Lead dont l'envoi a échoué — projection minimale utilisée par replay_failed."""

    id: int
    cree_le: str
    email_visiteur: str
    niveau: NiveauLead
    brief_texte: str
    tentatives_envoi: int
