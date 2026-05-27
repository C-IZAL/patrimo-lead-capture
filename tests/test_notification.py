"""Tests de l'envoi du brief cabinet via Resend (httpx mocké) + wrapper persistence."""
from __future__ import annotations

import sqlite3

import httpx
import pytest

from lead_capture_engine import (
    DISCLAIMER_AMF,
    NIVEAU_CHAUD,
    NIVEAU_TIEDE,
    AngleEntree,
    Brief,
    CleApiManquante,
    Reponse,
    Visiteur,
    enregistrer_lead,
    envoyer_brief_cabinet,
    init_db,
    notifier_avec_persistence,
)


# ──────────────────────────────────────────────────────────────────────
# Mocks httpx
# ──────────────────────────────────────────────────────────────────────


class _MockResponse:
    def __init__(self, status_code: int, text: str = "") -> None:
        self.status_code = status_code
        self.text = text


class _MockHttp:
    """Imite httpx.Client : méthode .post(url, **kwargs)."""

    def __init__(self, reponses_canned: list) -> None:
        self._reponses = list(reponses_canned)
        self.appels: list[dict] = []

    def post(self, url: str, **kwargs):
        self.appels.append({"url": url, **kwargs})
        if not self._reponses:
            raise AssertionError("Mock http : plus de réponses canned disponibles.")
        r = self._reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def _brief() -> Brief:
    return Brief(
        resume_situation="Visiteur post-cession, recherche d'accompagnement.",
        angles_entree=(
            AngleEntree(titre="Transmission", pourquoi="Patrimoine élevé, enfants."),
            AngleEntree(titre="Placement liquidités", pourquoi="Cash important à structurer."),
        ),
        points_attention=("Aucun conseiller actuel.",),
        disclaimer=DISCLAIMER_AMF,
    )


def _visiteur() -> Visiteur:
    return Visiteur(email="alice@example.com", consentement_rgpd_donne_le="2026-05-27T10:00:00")


@pytest.fixture(autouse=True)
def _isoler_env(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_mock_xxx")
    monkeypatch.delenv("CABINET_EMAIL_DEST", raising=False)


# ──────────────────────────────────────────────────────────────────────
# envoyer_brief_cabinet — succès et structure du payload
# ──────────────────────────────────────────────────────────────────────


def test_envoi_succes_200_retourne_true(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, '{"id":"abc"}')])
    ok, erreur = envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert ok is True
    assert erreur is None
    assert len(http.appels) == 1


def test_envoi_url_resend(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert http.appels[0]["url"] == "https://api.resend.com/emails"


def test_envoi_authorization_header(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    headers = http.appels[0].get("headers", {})
    assert headers.get("Authorization") == "Bearer re_mock_xxx"


def test_envoi_destinataire_depuis_config(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    payload = http.appels[0]["json"]
    assert payload["to"] == [config_cabinet_cgp.branding.email_cabinet_dest]


def test_envoi_destinataire_override_env(config_cabinet_cgp, monkeypatch):
    monkeypatch.setenv("CABINET_EMAIL_DEST", "override@example.com")
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    payload = http.appels[0]["json"]
    assert payload["to"] == ["override@example.com"]


def test_envoi_from_sandbox_resend(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    payload = http.appels[0]["json"]
    assert payload["from"] == "onboarding@resend.dev"


def test_envoi_sujet_inclut_niveau_email_et_nom_cabinet(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    sujet = http.appels[0]["json"]["subject"]
    assert "Chaud" in sujet
    assert "alice@example.com" in sujet
    assert config_cabinet_cgp.branding.nom_cabinet in sujet


def test_envoi_html_contient_disclaimer(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    html = http.appels[0]["json"]["html"]
    assert DISCLAIMER_AMF in html


def test_envoi_html_contient_resume_et_angles(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    html = http.appels[0]["json"]["html"]
    assert "Visiteur post-cession" in html
    assert "Transmission" in html
    assert "Placement liquidités" in html


def test_envoi_timeout_8s(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(200, "")])
    envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert http.appels[0].get("timeout") == 8


# ──────────────────────────────────────────────────────────────────────
# envoyer_brief_cabinet — gestion d'erreurs et retry
# ──────────────────────────────────────────────────────────────────────


def test_envoi_500_retry_puis_succes(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(500, "Internal Error"), _MockResponse(200, "")])
    ok, erreur = envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert ok is True
    assert erreur is None
    assert len(http.appels) == 2


def test_envoi_500_deux_fois_echec_definitif(config_cabinet_cgp):
    http = _MockHttp([_MockResponse(500, "boom"), _MockResponse(503, "still boom")])
    ok, erreur = envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert ok is False
    assert erreur and "503" in erreur


def test_envoi_timeout_definitif(config_cabinet_cgp):
    http = _MockHttp([
        httpx.ReadTimeout("timed out"),
        httpx.ReadTimeout("timed out again"),
    ])
    ok, erreur = envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)
    assert ok is False
    assert erreur and "timeout" in erreur.lower()


def test_envoi_cle_resend_manquante_leve(config_cabinet_cgp, monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    http = _MockHttp([])
    with pytest.raises(CleApiManquante, match="RESEND_API_KEY"):
        envoyer_brief_cabinet(_brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http)


# ──────────────────────────────────────────────────────────────────────
# notifier_avec_persistence — wrapper SQLite
# ──────────────────────────────────────────────────────────────────────


def test_notifier_avec_persistence_succes_marque_envoye(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db, cree_le="t1", email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD, reponses=[Reponse("q1", "55_64")],
        brief_texte="Brief existant",
    )
    http = _MockHttp([_MockResponse(200, "")])
    notifier_avec_persistence(
        db, lead_id, _brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp, http=http
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, erreur_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row == ("ENVOYE", None)


def test_notifier_avec_persistence_echec_marque_echec(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db, cree_le="t1", email_visiteur="bob@example.com",
        niveau=NIVEAU_TIEDE, reponses=[Reponse("q1", "55_64")],
    )
    http = _MockHttp([_MockResponse(500, "down"), _MockResponse(500, "still down")])
    notifier_avec_persistence(
        db, lead_id, _brief(), NIVEAU_TIEDE, _visiteur(), config_cabinet_cgp, http=http
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, tentatives_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row[0] == "ECHEC"
        assert row[1] == 1  # 1 incrément (peu importe le nb d'essais HTTP internes)


def test_notifier_avec_persistence_cle_resend_manquante_marque_echec(
    config_cabinet_cgp, tmp_path, monkeypatch
):
    """RESEND_API_KEY absente : pas d'exception au visiteur, lead persisté en ECHEC."""
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db, cree_le="t1", email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD, reponses=[Reponse("q1", "55_64")],
    )
    notifier_avec_persistence(
        db, lead_id, _brief(), NIVEAU_CHAUD, _visiteur(), config_cabinet_cgp,
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, erreur_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row[0] == "ECHEC"
        assert "RESEND_API_KEY" in row[1]


def test_notifier_avec_persistence_ne_leve_pas_au_visiteur(config_cabinet_cgp, tmp_path):
    """Garantit que même en cas d'échec, le caller (app.py) ne voit aucune exception."""
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db, cree_le="t1", email_visiteur="bob@example.com",
        niveau=NIVEAU_TIEDE, reponses=[Reponse("q1", "55_64")],
    )
    http = _MockHttp([
        httpx.ReadTimeout("t"),
        httpx.ReadTimeout("t"),
    ])
    # Ne doit PAS lever — c'est le contrat (mode dégradé).
    notifier_avec_persistence(
        db, lead_id, _brief(), NIVEAU_TIEDE, _visiteur(), config_cabinet_cgp, http=http
    )
