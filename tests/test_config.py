"""Tests de la lecture d'environnement (clé Anthropic, modèle, clé Resend)."""
from __future__ import annotations

import pytest

from lead_capture_engine import (
    CleApiManquante,
    get_anthropic_key,
    get_anthropic_model,
    get_resend_key,
)


def test_get_anthropic_key_lit_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-xxx")
    assert get_anthropic_key() == "sk-ant-xxx"


def test_get_anthropic_key_manquante(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(CleApiManquante, match="ANTHROPIC_API_KEY"):
        get_anthropic_key()


def test_get_anthropic_key_vide(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(CleApiManquante):
        get_anthropic_key()


def test_get_anthropic_model_defaut(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    assert get_anthropic_model() == "claude-sonnet-4-6"


def test_get_anthropic_model_personnalise(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-4-7")
    assert get_anthropic_model() == "claude-opus-4-7"


def test_get_resend_key_lit_env(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_xxx")
    assert get_resend_key() == "re_xxx"


def test_get_resend_key_manquante(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    with pytest.raises(CleApiManquante, match="RESEND_API_KEY"):
        get_resend_key()


def test_get_resend_key_vide(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "")
    with pytest.raises(CleApiManquante):
        get_resend_key()
