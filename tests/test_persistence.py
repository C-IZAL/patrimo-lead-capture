"""Tests de la persistance SQLite des leads."""
from __future__ import annotations

import json
import sqlite3

import pytest

from lead_capture_engine import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    LeadEchec,
    Reponse,
    enregistrer_lead,
    init_db,
    lister_echecs,
    marquer_echec,
    marquer_envoye,
)


def _reponses_typees() -> list[Reponse]:
    return [
        Reponse("q1", "55_64"),
        Reponse("q3", ("cession_entreprise", "vente_immo")),
        Reponse("q5", "1m_3m"),
        Reponse("q8", "Texte libre du visiteur."),
    ]


def test_init_db_cree_table(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    with sqlite3.connect(db) as conn:
        cur = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='leads'"
        )
        assert cur.fetchone() is not None


def test_init_db_idempotent(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    init_db(db)  # second appel ne doit pas planter
    init_db(db)


def test_enregistrer_lead_retourne_id_positif(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD,
        reponses=_reponses_typees(),
        rapport_texte="Rapport texte",
        brief_texte="Brief HTML",
    )
    assert isinstance(lead_id, int)
    assert lead_id > 0


def test_enregistrer_lead_statut_initial_en_attente(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD,
        reponses=_reponses_typees(),
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, tentatives_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row == ("EN_ATTENTE", 0)


def test_enregistrer_lead_serialise_reponses_en_json(tmp_path):
    """Les tuples sont convertis en list pour JSON."""
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD,
        reponses=_reponses_typees(),
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT reponses_json FROM leads WHERE id = ?", (lead_id,)
        ).fetchone()
        data = json.loads(row[0])
        assert isinstance(data, list)
        # Vérifie qu'un tuple multi-choix est sérialisé en list non vide.
        q3 = next(r for r in data if r["question_code"] == "q3")
        assert q3["valeur"] == ["cession_entreprise", "vente_immo"]
        q5 = next(r for r in data if r["question_code"] == "q5")
        assert q5["valeur"] == "1m_3m"


def test_marquer_envoye_change_statut(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=NIVEAU_TIEDE,
        reponses=_reponses_typees(),
    )
    marquer_envoye(db, lead_id)
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, erreur_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row[0] == "ENVOYE"
        assert row[1] is None


def test_marquer_echec_ecrit_erreur_et_incremente(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="bob@example.com",
        niveau=NIVEAU_FROID,
        reponses=_reponses_typees(),
    )
    marquer_echec(db, lead_id, "HTTP 500")
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT statut_envoi, erreur_envoi, tentatives_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row == ("ECHEC", "HTTP 500", 1)


def test_marquer_echec_plusieurs_fois_incremente(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="bob@example.com",
        niveau=NIVEAU_FROID,
        reponses=_reponses_typees(),
    )
    marquer_echec(db, lead_id, "HTTP 500")
    marquer_echec(db, lead_id, "Timeout")
    marquer_echec(db, lead_id, "HTTP 503")
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT erreur_envoi, tentatives_envoi FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row == ("HTTP 503", 3)


def test_lister_echecs_filtre_par_statut(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    id_envoye = enregistrer_lead(
        db, cree_le="t1", email_visiteur="ok@a.fr", niveau=NIVEAU_CHAUD,
        reponses=_reponses_typees(), brief_texte="Brief OK",
    )
    id_echec = enregistrer_lead(
        db, cree_le="t2", email_visiteur="ko@a.fr", niveau=NIVEAU_TIEDE,
        reponses=_reponses_typees(), brief_texte="Brief KO",
    )
    id_en_attente = enregistrer_lead(
        db, cree_le="t3", email_visiteur="wait@a.fr", niveau=NIVEAU_FROID,
        reponses=_reponses_typees(),
    )
    marquer_envoye(db, id_envoye)
    marquer_echec(db, id_echec, "Timeout")

    echecs = lister_echecs(db)
    assert len(echecs) == 1
    assert isinstance(echecs[0], LeadEchec)
    assert echecs[0].id == id_echec
    assert echecs[0].email_visiteur == "ko@a.fr"
    assert echecs[0].niveau == NIVEAU_TIEDE
    assert echecs[0].brief_texte == "Brief KO"
    assert echecs[0].tentatives_envoi == 1
    assert id_envoye not in {e.id for e in echecs}
    assert id_en_attente not in {e.id for e in echecs}


def test_lister_echecs_vide_si_aucun_echec(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    assert lister_echecs(db) == []


def test_lister_echecs_sur_db_vide(tmp_path):
    """Doit fonctionner même sans init préalable (init implicite)."""
    db = tmp_path / "leads.db"
    init_db(db)
    assert lister_echecs(db) == []


def test_marquer_envoye_sur_id_inexistant_silencieux(tmp_path):
    """Robustesse : ne lève pas si l'id n'existe pas (cas race condition)."""
    db = tmp_path / "leads.db"
    init_db(db)
    marquer_envoye(db, 99999)  # ne doit pas lever


def test_enregistrer_lead_rapport_et_brief_nullables(tmp_path):
    db = tmp_path / "leads.db"
    init_db(db)
    lead_id = enregistrer_lead(
        db,
        cree_le="2026-05-27T10:00:00",
        email_visiteur="alice@example.com",
        niveau=NIVEAU_CHAUD,
        reponses=_reponses_typees(),
        # rapport_texte et brief_texte omis
    )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT rapport_texte, brief_texte FROM leads WHERE id = ?",
            (lead_id,),
        ).fetchone()
        assert row == (None, None)
