"""Moteur générique de capture et qualification de leads.

Façade pure : ré-exporte les symboles publics. Le métier vit dans `tenants/<slug>.yaml`.
"""
from .config import (
    CleApiManquante,
    get_anthropic_key,
    get_anthropic_model,
    get_resend_key,
)
from .config_tenant import ConfigTenantInvalide, charger_config
from .disclaimers import (
    DISCLAIMER_AMF,
    VOCABULAIRE_INTERDIT,
    valider_vocabulaire_prudentiel,
)
from .generator import (
    BriefInvalide,
    RapportInvalide,
    generer_brief_cabinet,
    generer_rapport_visiteur,
)
from .prompts import (
    construire_prompt_brief_cabinet,
    construire_prompt_rapport_visiteur,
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
    AngleEntree,
    AxeAttention,
    BrandingTenant,
    Brief,
    ConfigTenant,
    LeadEchec,
    Meta,
    NiveauLead,
    Option,
    ParametresScoring,
    Question,
    Rapport,
    RegleCritere,
    Reponse,
    StatutEnvoi,
    TemplateBrief,
    TemplateRapport,
    TypeQuestion,
    Verification,
    Visiteur,
)
from .notification import (
    envoyer_brief_cabinet,
    envoyer_html_au_cabinet,
    notifier_avec_persistence,
    rendre_html_brief,
)
from .persistence import (
    enregistrer_lead,
    init_db,
    lister_echecs,
    marquer_echec,
    marquer_envoye,
)

__all__ = [
    "DISCLAIMER_AMF",
    "NIVEAU_CHAUD",
    "NIVEAU_FROID",
    "NIVEAU_TIEDE",
    "VOCABULAIRE_INTERDIT",
    "AngleEntree",
    "AxeAttention",
    "BrandingTenant",
    "Brief",
    "BriefInvalide",
    "CleApiManquante",
    "ConfigTenant",
    "ConfigTenantInvalide",
    "LeadEchec",
    "Meta",
    "NiveauLead",
    "Option",
    "ParametresScoring",
    "Question",
    "Rapport",
    "RapportInvalide",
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
    "construire_prompt_brief_cabinet",
    "construire_prompt_rapport_visiteur",
    "enregistrer_lead",
    "envoyer_brief_cabinet",
    "envoyer_html_au_cabinet",
    "evaluer",
    "generer_brief_cabinet",
    "generer_rapport_visiteur",
    "get_anthropic_key",
    "get_anthropic_model",
    "get_question",
    "get_resend_key",
    "init_db",
    "lister_echecs",
    "lister_questions",
    "marquer_echec",
    "marquer_envoye",
    "notifier_avec_persistence",
    "rendre_html_brief",
    "valider_reponses",
    "valider_vocabulaire_prudentiel",
]
