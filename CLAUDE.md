# patrimo-lead-capture

Mini-produit B2B livré clé-en-main à un cabinet CGP : landing brandée → parcours qualification 10 questions → rapport visiteur LLM → notification cabinet avec brief commercial + CTA Calendly. 3ᵉ build PATRIMO.

## Thèse d'architecture

**Moteur 100 % générique + métier 100 % en YAML tenant.** Le moteur (`lead_capture_engine/`) ne contient aucun terme métier (pas de « patrimoine », pas de « CGP », pas de « AMF » hors du module `disclaimers.py`). Pour revendre le produit à un autre vertical (notaire, expert-comptable…), on n'écrit qu'un nouveau `tenants/<slug>.yaml`.

Continuité directe du Cycle 1 (Diagnostic IA, `~/Projets-CGP/patrimo-diagnostic-ia/`). Différences principales : scoring par 3 critères-règles (pas additif par axe), Q multi-choix et texte libre supportées, persistance SQLite, email transactionnel Resend, garde-fous AMF + RGPD gravés.

## Layout

```
lead_capture_engine/        # moteur générique (frozen dataclasses, fonctions pures)
  models.py                 # types de données
  config_tenant.py          # chargement + validation YAML
  questionnaire.py          # accès questions + validation réponses + visiteur (email, RGPD, Q8 ≤500)
  scoring.py                # 3 critères déterministes → NiveauLead {chaud, tiede, froid}
  disclaimers.py            # DISCLAIMER_AMF + VOCABULAIRE_INTERDIT + détection prudentielle
  config.py                 # env vars (Anthropic + Resend)
  prompts.py                # construire_prompt_rapport_visiteur + brief_cabinet (4 garde-fous AMF en system)
  generator.py              # generer_rapport_visiteur + brief_cabinet + verifier_aucune_donnee_inventee
  persistence.py            # SQLite : init_db, enregistrer_lead, marquer_envoye/echec, lister_echecs
  notification.py           # Resend via httpx : envoyer_brief_cabinet + notifier_avec_persistence
  replay_failed.py          # CLI : python -m lead_capture_engine.replay_failed
  smoke_test.py             # CLI : python -m lead_capture_engine.smoke_test [--with-llm] [--with-email]
  __init__.py               # façade pure
  # notification.py         (commit 3 — Resend)
  # replay_failed.py        (commit 3 — CLI replay)
  # smoke_test.py           (commit 3 — CLI ajustement #3)
tenants/
  cabinet-cgp.yaml          # 10 questions exactes (journal C3), branding + scoring + templates
data/
  .gitkeep                  # leads.db généré au runtime (git-ignored)
tests/                      # pytest, 100 % offline
  conftest.py               # fixtures chemin_cabinet_cgp + config_cabinet_cgp
  fixtures/
    smoke_profils.yaml      # 5 profils canoniques (ajustement #3) — rejoués à chaque pytest
app.py                      # UI Streamlit (parcours visiteur, niveau invisible UX-1)
.streamlit/config.toml      # palette PATRIMO V3
conftest.py                 # ancrage rootdir pytest
```

## Règles dures (gravées en dur, non désactivables via YAML)

- **AMF-1** : `DISCLAIMER_AMF` (`disclaimers.py`) en pied du rapport visiteur ET dans l'email cabinet (concat dans `generator.py` au commit 2).
- **AMF-2** : vocabulaire prudentiel imposé via system prompts (commit 2). Détection dans `valider_vocabulaire_prudentiel()`.
- **AMF-3** : aucun produit financier nommé dans les sorties LLM (commit 2).
- **AMF-4** : aucune question sur le profil investisseur risque/rendement dans le YAML — vérifié par `test_cabinet_cgp_yaml.py::test_garde_fou_amf4_aucune_question_profil_investisseur`.
- **RGPD-1** : consentement explicite obligatoire dans `valider_reponses` (champ `Visiteur.consentement_rgpd_donne_le`).
- **RGPD-2** : mention durée 12 mois dans l'UI (commit 4).
- **SEC-1** : secrets via `os.environ` exclusivement (jamais `st.secrets`) — pattern `stack-dev-cycle1`.
- **Q8-1** : texte libre ≤ 500 char gravé dans le moteur (`valider_reponses` lève si dépassement). Doublé par `max_chars=500` côté front (commit 4).
- **SCORING-1** : Q5 (`prefere_pas_repondre`) plafonne le niveau à Tiède. `info manquante + 2 vrais → Tiède jamais Chaud`. Couvert par 3 tests dédiés dans `test_scoring.py` (ajustement #1 du plan v2).
- **UX-1** : le niveau de scoring n'est **jamais** affiché au visiteur — usage interne (base SQLite + sujet email cabinet). À enforcer dans `app.py` (commit 4).
- **HALLU-1** : sortie LLM ne doit jamais contenir un code de réponse absent de l'input — test anti-hallucination automatisé dans `test_generator.py` (commit 2).

## Roadmap commits

1. **Commit 1 (fait)** : moteur déterministe + tenant pilote + tests (76 tests verts, offline).
2. **Commit 2 (fait)** : couche LLM — `config.py` (Anthropic + Resend), `prompts.py` (4 garde-fous AMF gravés en system prompts), `generator.py` (cascade JSON 3 niveaux + 2 retries + disclaimer gravé en champ + helper anti-hallucination). 125 tests verts.
3. **Commit 3 (fait)** : persistance SQLite (`persistence.py`), notification Resend via httpx (`notification.py` — `envoyer_brief_cabinet` retourne `(bool, erreur)` sans lever au visiteur, mode dégradé robuste), CLI `replay_failed` + `smoke_test` (3 modes : offline / --with-llm / --with-email), fixture `tests/fixtures/smoke_profils.yaml` 5 profils rejoués à chaque pytest. 170 tests verts.
4. **Commit 4 (fait)** : UI Streamlit (`app.py` + `.streamlit/config.toml` palette V3). Parcours brandé, 10 questions rendues selon type (radio/multiselect/text_area max 500), RGPD consent + 12 mois, spinner pipeline sync (scoring → rapport → brief → persistence → mail), affichage rapport SANS aucun niveau (UX-1), CTA Calendly avec fallback mailto. Mode dégradé : si brief LLM ou Resend échouent, le rapport est affiché normalement et le lead reste en SQLite pour replay.
5. **Commit 5** : YAML pilote enrichi (templates rédigés) + déploiement Streamlit Cloud + README acheteur.

## Variables d'environnement

- `ANTHROPIC_API_KEY` (requise commit 2+) — lue via `os.environ`, fallback `.env` via `python-dotenv`.
- `ANTHROPIC_MODEL` (optionnelle, défaut `claude-sonnet-4-6`).
- `RESEND_API_KEY` (requise commit 3+).
- `CABINET_EMAIL_DEST` (optionnelle, override `branding.email_cabinet_dest` du YAML).
- `TENANT_CONFIG` (optionnelle, défaut `tenants/cabinet-cgp.yaml`) — utilisé par `app.py` et les CLI.
- `LEADS_DB` (optionnelle, défaut `data/leads.db`) — utilisé par `app.py`.

## Commandes

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
# commit 4+ :
streamlit run app.py
# commit 3+ :
python -m lead_capture_engine.smoke_test           # offline (scoring seul)
python -m lead_capture_engine.smoke_test --with-llm --with-email  # bout en bout
python -m lead_capture_engine.replay_failed        # rejoue les leads ECHEC
```

## API publique (commits 1 + 2)

```python
from lead_capture_engine import (
    # tenant (commit 1)
    charger_config, ConfigTenant, ConfigTenantInvalide,
    BrandingTenant, Meta, Question, Option, ParametresScoring, RegleCritere,
    Verification, TemplateRapport, TemplateBrief, TypeQuestion,
    # questionnaire (commit 1)
    lister_questions, get_question, valider_reponses, ReponsesInvalides,
    Reponse, Visiteur,
    # scoring (commit 1)
    evaluer, NiveauLead, NIVEAU_CHAUD, NIVEAU_TIEDE, NIVEAU_FROID,
    # disclaimers (commit 1)
    DISCLAIMER_AMF, VOCABULAIRE_INTERDIT, valider_vocabulaire_prudentiel,
    # env vars (commit 2)
    get_anthropic_key, get_anthropic_model, get_resend_key, CleApiManquante,
    # prompts (commit 2)
    construire_prompt_rapport_visiteur, construire_prompt_brief_cabinet,
    # generator (commit 2)
    generer_rapport_visiteur, generer_brief_cabinet,
    Rapport, Brief, AxeAttention, AngleEntree,
    RapportInvalide, BriefInvalide,
    # persistance (commit 3)
    init_db, enregistrer_lead, marquer_envoye, marquer_echec, lister_echecs,
    LeadEchec, StatutEnvoi,
    # notification (commits 3 + 4)
    envoyer_brief_cabinet, envoyer_html_au_cabinet, notifier_avec_persistence,
    rendre_html_brief,  # exposé en commit 4 pour app.py (stockage HTML en DB)
)
# Helpers internes (commit 2) :
from lead_capture_engine.generator import (
    rendu_texte_rapport, rendu_texte_brief, verifier_aucune_donnee_inventee,
)
```

## Workflow de build (rappel session)

- Validation diff par Corentin AVANT chaque `git commit`. Présenter `git status` + `git diff --cached`.
- `rm -f .git/index.lock` juste avant `git commit` (pattern récurrent).
- Commit 4 (UI) : STOP avant commit, demander à Corentin de lancer `streamlit run app.py` en local, attendre validation visuelle.
