"""CLI : rejoue les leads en statut ECHEC stockés en SQLite.

Usage :
  python -m lead_capture_engine.replay_failed
  python -m lead_capture_engine.replay_failed --db data/leads.db --config tenants/cabinet-cgp.yaml
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .config_tenant import charger_config
from .models import ConfigTenant, LeadEchec
from .notification import envoyer_html_au_cabinet
from .persistence import lister_echecs, marquer_echec, marquer_envoye

_CHEMIN_DB_DEFAUT = Path("data/leads.db")
_CHEMIN_CONFIG_DEFAUT = Path("tenants/cabinet-cgp.yaml")


def reenvoyer_tous(
    db_path: str | Path,
    config: ConfigTenant,
    *,
    http: Any = None,
) -> tuple[int, int]:
    """Rejoue tous les leads ECHEC. Retourne (succes, echecs)."""
    echecs_initiaux = lister_echecs(db_path)
    succes = 0
    nouveaux_echecs = 0
    for lead in echecs_initiaux:
        if _reenvoyer_lead(db_path, lead, config, http=http):
            succes += 1
        else:
            nouveaux_echecs += 1
    return succes, nouveaux_echecs


def _reenvoyer_lead(
    db_path: str | Path,
    lead: LeadEchec,
    config: ConfigTenant,
    *,
    http: Any = None,
) -> bool:
    sujet = (
        f"[Lead {lead.niveau.libelle}] {lead.email_visiteur} "
        f"— {config.branding.nom_cabinet}"
    )
    ok, erreur = envoyer_html_au_cabinet(sujet, lead.brief_texte, config, http=http)
    if ok:
        marquer_envoye(db_path, lead.id)
        return True
    marquer_echec(db_path, lead.id, erreur or "Erreur inconnue (replay)")
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Rejoue les leads ECHEC stockés en SQLite via Resend."
    )
    parser.add_argument("--db", default=str(_CHEMIN_DB_DEFAUT))
    parser.add_argument("--config", default=str(_CHEMIN_CONFIG_DEFAUT))
    args = parser.parse_args(argv)

    db = Path(args.db)
    if not db.exists():
        print(f"DB introuvable : {db} — rien à rejouer.")
        return 0

    config = charger_config(args.config)
    succes, echecs = reenvoyer_tous(db, config)
    print(f"Replay terminé : {succes} succès, {echecs} nouveaux échecs.")
    return 0 if echecs == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
