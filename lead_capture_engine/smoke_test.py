"""CLI : rejoue les profils canoniques de tests/fixtures/smoke_profils.yaml.

Trois modes :
  python -m lead_capture_engine.smoke_test                 # scoring offline
  python -m lead_capture_engine.smoke_test --with-llm      # + rapport + brief (Anthropic réel)
  python -m lead_capture_engine.smoke_test --with-email    # + envoi cabinet (Resend réel)

Le mode offline est exécuté à chaque pytest via tests/test_smoke_profils.py
(non-régression scoring). Les modes --with-llm / --with-email demandent les
clés d'env correspondantes.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .config_tenant import charger_config
from .generator import generer_brief_cabinet, generer_rapport_visiteur
from .models import (
    NIVEAU_CHAUD,
    NIVEAU_FROID,
    NIVEAU_TIEDE,
    Brief,
    ConfigTenant,
    NiveauLead,
    Reponse,
    Visiteur,
)
from .notification import envoyer_brief_cabinet
from .questionnaire import ReponsesInvalides, valider_reponses
from .scoring import evaluer

_CHEMIN_CONFIG_DEFAUT = Path("tenants/cabinet-cgp.yaml")
_CHEMIN_PROFILS_DEFAUT = Path("tests/fixtures/smoke_profils.yaml")

_NIVEAUX_PAR_CODE = {
    "chaud": NIVEAU_CHAUD,
    "tiede": NIVEAU_TIEDE,
    "froid": NIVEAU_FROID,
}


@dataclass(frozen=True)
class ProfilSmoke:
    nom: str
    visiteur: Visiteur
    reponses: tuple[Reponse, ...]
    niveau_attendu: NiveauLead


# ──────────────────────────────────────────────────────────────────────
# Chargement
# ──────────────────────────────────────────────────────────────────────


def charger_profils(path: str | Path) -> tuple[ProfilSmoke, ...]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    profils: list[ProfilSmoke] = []
    for entry in data["profils"]:
        v = entry["visiteur"]
        visiteur = Visiteur(
            email=v["email"],
            consentement_rgpd_donne_le=v["consentement_rgpd_donne_le"],
        )
        reponses = tuple(
            Reponse(code, _expanser_valeur(valeur))
            for code, valeur in entry["reponses"].items()
        )
        niveau = _NIVEAUX_PAR_CODE[entry["niveau_attendu"]]
        profils.append(
            ProfilSmoke(
                nom=entry["nom"],
                visiteur=visiteur,
                reponses=reponses,
                niveau_attendu=niveau,
            )
        )
    return tuple(profils)


def _expanser_valeur(valeur: Any) -> str | tuple[str, ...]:
    """Expand le marker `__REPEAT__:<char>:<count>` (utile pour fabriquer des
    chaînes longues sans corrompre la lisibilité du YAML). Convertit aussi
    les list YAML en tuple (pour les questions choix_multiple).
    """
    if isinstance(valeur, list):
        return tuple(valeur)
    if isinstance(valeur, str) and valeur.startswith("__REPEAT__:"):
        _, char, count = valeur.split(":", 2)
        return char * int(count)
    return valeur


# ──────────────────────────────────────────────────────────────────────
# Exécution par mode (chacun retourne (ok, message))
# ──────────────────────────────────────────────────────────────────────


def executer_offline(config: ConfigTenant, profil: ProfilSmoke) -> tuple[bool, str]:
    try:
        valider_reponses(config, profil.reponses, profil.visiteur)
    except ReponsesInvalides as exc:
        return False, f"validation KO : {exc}"
    niveau = evaluer(config, profil.reponses)
    if niveau != profil.niveau_attendu:
        return False, f"scoring={niveau.code} (attendu {profil.niveau_attendu.code})"
    return True, f"scoring={niveau.code}"


def executer_llm(
    config: ConfigTenant, profil: ProfilSmoke, *, client: Any
) -> tuple[bool, str, Brief | None]:
    try:
        rapport = generer_rapport_visiteur(config, profil.reponses, client=client)
        brief = generer_brief_cabinet(
            config, profil.reponses, profil.niveau_attendu, profil.visiteur, client=client
        )
    except Exception as exc:  # noqa: BLE001
        return False, f"LLM KO : {type(exc).__name__} : {exc}", None
    msg = f"rapport={len(rapport.axes_attention)} axes, brief={len(brief.angles_entree)} angles"
    return True, msg, brief


def executer_email(
    config: ConfigTenant,
    profil: ProfilSmoke,
    brief: Brief,
    *,
    http: Any = None,
) -> tuple[bool, str]:
    ok, erreur = envoyer_brief_cabinet(
        brief, profil.niveau_attendu, profil.visiteur, config, http=http
    )
    return (True, "email envoyé") if ok else (False, f"email KO : {erreur}")


# ──────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Rejoue les profils smoke (scoring obligatoire, LLM/email optionnels)."
    )
    parser.add_argument("--config", default=str(_CHEMIN_CONFIG_DEFAUT))
    parser.add_argument("--profils", default=str(_CHEMIN_PROFILS_DEFAUT))
    parser.add_argument("--with-llm", action="store_true", help="Génère réellement rapport+brief")
    parser.add_argument("--with-email", action="store_true", help="Envoie réellement au cabinet")
    args = parser.parse_args(argv)

    config = charger_config(args.config)
    profils = charger_profils(args.profils)

    client = None
    if args.with_llm:
        import anthropic

        from .config import get_anthropic_key

        client = anthropic.Anthropic(api_key=get_anthropic_key())

    succes = 0
    for i, profil in enumerate(profils, 1):
        prefix = f"[{i}/{len(profils)}] {profil.nom!r}"
        ok_off, msg_off = executer_offline(config, profil)
        if not ok_off:
            print(f"{prefix} : ✗ OFFLINE — {msg_off}")
            continue

        messages = [msg_off]
        ok_global = True
        brief: Brief | None = None

        if args.with_llm:
            ok_llm, msg_llm, brief = executer_llm(config, profil, client=client)
            messages.append(msg_llm)
            if not ok_llm:
                ok_global = False

        if args.with_email and ok_global:
            if brief is None:
                messages.append("email skipped (--with-email sans --with-llm)")
            else:
                ok_email, msg_email = executer_email(config, profil, brief)
                messages.append(msg_email)
                if not ok_email:
                    ok_global = False

        statut = "✓" if ok_global else "✗"
        print(f"{prefix} : {statut} {' | '.join(messages)}")
        if ok_global:
            succes += 1

    print(f"\nTotal : {succes}/{len(profils)} OK")
    return 0 if succes == len(profils) else 1


if __name__ == "__main__":
    sys.exit(main())
