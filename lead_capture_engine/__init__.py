"""Moteur générique de capture et qualification de leads.

Façade pure : ré-exporte les symboles publics. Le métier vit dans `tenants/<slug>.yaml`.
"""
from .config_tenant import ConfigTenantInvalide, charger_config
from .disclaimers import (
    DISCLAIMER_AMF,
    VOCABULAIRE_INTERDIT,
    valider_vocabulaire_prudentiel,
)
from .questionnaire import (
    ReponsesInvalides,
    get_question,
    lister_questions,
    valider_reponses,
)
from .scoring import evaluer
from .models import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    BrandingTenant,
    ConfigTenant,
    Meta,
    NiveauLead,
    Option,
    ParametresScoring,
    Question,
    RegleCritere,
    Reponse,
    StatutEnvoi,
    TemplateBrief,
    TemplateRapport,
    TypeQuestion,
    Verification,
    Visiteur,
)

__all__ = [
    "DISCLAIMER_AMF",
    "NIVEAU_CHAUD",
    "NIVEAU_FROID",
    "NIVEAU_TIEDE",
    "VOCABULAIRE_INTERDIT",
    "BrandingTenant",
    "ConfigTenant",
    "ConfigTenantInvalide",
    "Meta",
    "NiveauLead",
    "Option",
    "ParametresScoring",
    "Question",
    "RegleCritere",
    "Reponse",
    "ReponsesInvalides",
    "StatutEnvoi",
    "TemplateBrief",
    "TemplateRapport",
    "TypeQuestion",
    "Verification",
    "Visiteur",
    "charger_config",
    "evaluer",
    "get_question",
    "lister_questions",
    "valider_reponses",
    "valider_vocabulaire_prudentiel",
]
