"""Tests du CLI replay_failed (rejoue les leads ECHEC stockés en SQLite)."""
from __future__ import annotations

import sqlite3

import httpx
import pytest

from lead_capture_engine import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    Reponse,
    enregistrer_lead,
    init_db,
    marquer_echec,
)
from lead_capture_engine.replay_failed import reenvoyer_tous


class _MockResponse:
    def __init__(self, status_code: int, text: str = "") -> None:
        self.status_code = status_code
        self.text = text


class _MockHttp:
    def __init__(self, reponses: list) -> None:
        self._reponses = list(reponses)
        self.appels: list[dict] = []

    def post(self, url, **kwargs):
        self.appels.append({"url": url, **kwargs})
        if not self._reponses:
            raise AssertionError("Mock http : plus de réponses canned.")
        r = self._reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


@pytest.fixture(autouse=True)
def _isoler_env(monkeypatch):
    monkeypatch.setenv("RESEND_API_KEY", "re_mock_xxx")
    monkeypatch.delenv("CABINET_EMAIL_DEST", raising=False)


def _seed_lead(db_path, *, niveau, brief="<p>brief html</p>", marquer_en_echec=True) -> int:
    lead_id = enregistrer_lead(
        db_path,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=niveau,
        reponses=[Reponse("q1", "55_64")],
        brief_texte=brief,
    )
    if marquer_en_echec:
        marquer_echec(db_path, lead_id, "Erreur initiale")
    return lead_id


def test_reenvoyer_aucun_echec_aucun_envoi(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    http = _MockHttp([])
    succes, echecs = reenvoyer_tous(db, config_cabinet_cgp, http=http)
    assert succes == 0
    assert echecs == 0
    assert http.appels == []


def test_reenvoyer_succes_marque_envoye(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = _seed_lead(db, niveau=NIVEAU_CHAUD)
    http = _MockHttp([_MockResponse(200, '{"id":"abc"}')])
    succes, echecs = reenvoyer_tous(db, config_cabinet_cgp, http=http)
    assert (succes, echecs) == (1, 0)
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, erreur_envoi FROM leads WHERE id = ?", (lead_id,)
        ).fetchone()
        assert row == ("ENVOYE", None)


def test_reenvoyer_echec_garde_echec_incremente(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = _seed_lead(db, niveau=NIVEAU_TIEDE)
    # 1 tentative initiale (marquer_echec dans _seed_lead) → 2 tentatives HTTP du retry interne
    # de envoyer_html_au_cabinet → 1 incrément côté marquer_echec.
    http = _MockHttp([
        _MockResponse(503, "down"),
        _MockResponse(503, "still down"),
    ])
    succes, echecs = reenvoyer_tous(db, config_cabinet_cgp, http=http)
    assert (succes, echecs) == (0, 1)
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, tentatives_envoi FROM leads WHERE id = ?", (lead_id,)
        ).fetchone()
        assert row[0] == "ECHEC"
        assert row[1] == 2  # 1 (initial) + 1 (replay)


def test_reenvoyer_plusieurs_leads_mixte(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    id1 = _seed_lead(db, niveau=NIVEAU_CHAUD, brief="<p>HTML 1</p>")
    id2 = _seed_lead(db, niveau=NIVEAU_FROID, brief="<p>HTML 2</p>")
    # 2 leads ECHEC. Premier réussit, deuxième échoue (2 retries 500).
    http = _MockHttp([
        _MockResponse(200, ""),
        _MockResponse(500, "boom"),
        _MockResponse(500, "boom"),
    ])
    succes, echecs = reenvoyer_tous(db, config_cabinet_cgp, http=http)
    assert (succes, echecs) == (1, 1)
    with sqlite3.connect(db) as conn:
        statuts = dict(conn.execute("SELECT id, statut_envoi FROM leads").fetchall())
        assert statuts[id1] == "ENVOYE"
        assert statuts[id2] == "ECHEC"


def test_reenvoyer_sujet_inclut_niveau_et_email(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    _seed_lead(db, niveau=NIVEAU_CHAUD)
    http = _MockHttp([_MockResponse(200, "")])
    reenvoyer_tous(db, config_cabinet_cgp, http=http)
    sujet = http.appels[0]["json"]["subject"]
    assert "Chaud" in sujet
    assert "alice@example.com" in sujet


def test_reenvoyer_html_est_brief_texte_stocke(config_cabinet_cgp, tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    _seed_lead(db, niveau=NIVEAU_CHAUD, brief="<p>HTML SPECIFIQUE 12345</p>")
    http = _MockHttp([_MockResponse(200, "")])
    reenvoyer_tous(db, config_cabinet_cgp, http=http)
    assert http.appels[0]["json"]["html"] == "<p>HTML SPECIFIQUE 12345</p>"
