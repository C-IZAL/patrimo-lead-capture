"""Persistance SQLite des leads (stdlib sqlite3, pas de dépendance lourde).

Schéma intentionnellement plat : la projection complète d'un Lead n'est jamais
relue depuis la base. Seul le brief_texte HTML est restitué pour le replay.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from pathlib import Path

from .models import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    LeadEchec,
    NiveauLead,
    Reponse,
)

_NIVEAUX_PAR_CODE = {n.code: n for n in (NIVEAU_CHAUD, NIVEAU_TIEDE, NIVEAU_FROID)}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cree_le TEXT NOT NULL,
    email_visiteur TEXT NOT NULL,
    niveau TEXT NOT NULL,
    reponses_json TEXT NOT NULL,
    rapport_texte TEXT,
    brief_texte TEXT,
    statut_envoi TEXT NOT NULL DEFAULT 'EN_ATTENTE',
    erreur_envoi TEXT,
    tentatives_envoi INTEGER NOT NULL DEFAULT 0
)
"""


def init_db(path: str | Path = "data/leads.db") -> None:
    """Crée la table `leads` si elle n'existe pas. Idempotent."""
    chemin = Path(path)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(chemin) as conn:
        conn.execute(_SCHEMA)


def enregistrer_lead(
    path: str | Path,
    *,
    cree_le: str,
    email_visiteur: str,
    niveau: NiveauLead,
    reponses: Sequence[Reponse],
    rapport_texte: str | None = None,
    brief_texte: str | None = None,
) -> int:
    """Insère un lead avec statut EN_ATTENTE. Retourne l'id généré."""
    serialise = json.dumps(
        [
            {
                "question_code": r.question_code,
                "valeur": list(r.valeur) if isinstance(r.valeur, tuple) else r.valeur,
            }
            for r in reponses
        ],
        ensure_ascii=False,
    )
    with sqlite3.connect(path) as conn:
        cur = conn.execute(
            "INSERT INTO leads "
            "(cree_le, email_visiteur, niveau, reponses_json, rapport_texte, brief_texte) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (cree_le, email_visiteur, niveau.code, serialise, rapport_texte, brief_texte),
        )
        return cur.lastrowid


def marquer_envoye(path: str | Path, lead_id: int) -> None:
    """Passe le lead à statut ENVOYE et efface l'erreur précédente s'il y en avait une."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            "UPDATE leads SET statut_envoi = 'ENVOYE', erreur_envoi = NULL WHERE id = ?",
            (lead_id,),
        )


def marquer_echec(path: str | Path, lead_id: int, erreur: str) -> None:
    """Passe le lead à statut ECHEC, enregistre l'erreur, incrémente le compteur de tentatives."""
    with sqlite3.connect(path) as conn:
        conn.execute(
            "UPDATE leads SET statut_envoi = 'ECHEC', erreur_envoi = ?, "
            "tentatives_envoi = tentatives_envoi + 1 WHERE id = ?",
            (erreur, lead_id),
        )


def lister_echecs(path: str | Path) -> list[LeadEchec]:
    """Retourne les leads en statut ECHEC, triés par id croissant."""
    with sqlite3.connect(path) as conn:
        rows = conn.execute(
            "SELECT id, cree_le, email_visiteur, niveau, brief_texte, tentatives_envoi "
            "FROM leads WHERE statut_envoi = 'ECHEC' ORDER BY id"
        ).fetchall()
    return [
        LeadEchec(
            id=row[0],
            cree_le=row[1],
            email_visiteur=row[2],
            niveau=_NIVEAUX_PAR_CODE[row[3]],
            brief_texte=row[4] or "",
            tentatives_envoi=row[5],
        )
        for row in rows
    ]
