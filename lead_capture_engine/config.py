"""Lecture des paramètres d'environnement pour les couches LLM et email.

Secrets via os.environ exclusivement (jamais st.secrets) — pattern stack-dev-cycle1.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

_MODELE_DEFAUT = "claude-sonnet-4-6"


class CleApiManquante(RuntimeError):
    """Levée quand une clé d'API requise est absente de l'environnement."""


def get_anthropic_key() -> str:
    cle = os.environ.get("ANTHROPIC_API_KEY")
    if not cle:
        raise CleApiManquante(
            "Variable d'environnement ANTHROPIC_API_KEY absente. "
            "Définissez-la dans le fichier .env ou dans l'environnement."
        )
    return cle


def get_anthropic_model() -> str:
    return os.environ.get("ANTHROPIC_MODEL", _MODELE_DEFAUT)


def get_resend_key() -> str:
    cle = os.environ.get("RESEND_API_KEY")
    if not cle:
        raise CleApiManquante(
            "Variable d'environnement RESEND_API_KEY absente. "
            "Définissez-la dans le fichier .env ou dans l'environnement."
        )
    return cle
