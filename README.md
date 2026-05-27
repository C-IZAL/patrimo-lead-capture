# PATRIMO Lead Capture

> **3 à 5 prospects qualifiés par mois sans courir après.**
> Mini-bilan patrimonial automatisé, brandé à vos couleurs, livré clé-en-main à votre cabinet.

🔗 **Démo live** — [cabinet-cgp-lead-capture.streamlit.app](https://cabinet-cgp-lead-capture.streamlit.app/)

---

## Le problème que ça résout

Votre site capte rarement plus d'un ou deux contacts par mois. Ceux qui prennent contact n'ont pas toujours le profil attendu, et vous découvrez leur situation pendant le premier rendez-vous — parfois pour constater qu'il n'y a pas de matière à un accompagnement.

PATRIMO Lead Capture transforme votre signature mail, vos publications LinkedIn ou un coin de votre site en un **mini-bilan patrimonial gratuit en 2 minutes**. Vos visiteurs obtiennent un diagnostic immédiat et personnalisé, et vous recevez un brief commercial structuré dans votre boîte mail à chaque lead capté.

## Ce que vous obtenez

### Pour vos visiteurs

Une landing brandée à vos couleurs (nom de cabinet, baseline, accroche), un parcours de 10 questions claires sur leur situation patrimoniale, puis un mini-bilan personnalisé : diagnostic en 2-3 phrases, **3 axes d'attention** ciblés, invitation à prendre rendez-vous avec votre cabinet.

![Mini-bilan visiteur — diagnostic + 3 axes d'attention + CTA Cabinet CGP](docs/rapport-visiteur.png)

### Pour vous

Un email arrive dans votre boîte à chaque lead capté. Pas un simple notification : un **brief commercial structuré** avec le niveau de chaleur du lead, un résumé factuel de sa situation, **2 angles d'entrée recommandés** pour ouvrir la discussion, et les points d'attention à clarifier. Vous arrivez au premier rendez-vous en sachant exactement de quoi parler.

![Brief cabinet — niveau du lead, résumé, 2 angles d'entrée, points d'attention](docs/brief-cabinet.png)

## En 3 étapes

1. **Votre visiteur** clique sur le lien dans votre signature mail, votre site, ou vos publications LinkedIn. Il arrive sur une landing à vos couleurs.
2. **Il répond** à 10 questions structurées (≈ 2 minutes) et reçoit immédiatement son mini-bilan personnalisé.
3. **Vous recevez** un brief commercial prêt pour le premier RDV. Vous appelez le prospect avec un angle précis et des points d'attention identifiés.

## Conformité encadrée

PATRIMO Lead Capture est conçu pour rester dans le cadre du **conseil non personnalisé** : le mini-bilan éclaire le visiteur sur sa situation, sans formuler de recommandation actionnable.

### Garde-fous AMF (gravés dans le produit, non modifiables)

- **Aucun produit financier nommé** dans les sorties (ni PEA, ni assurance-vie spécifique, ni SCPI…). Toute recommandation est renvoyée vers un échange avec votre cabinet.
- **Aucune question sur le profil investisseur** (appétence au risque, espérance de rendement) — éviterait la requalification en conseil réglementé.
- **Vocabulaire prudentiel imposé** : « axes d'attention », « questions à creuser » — jamais « vous devez », « investissez dans », « votre stratégie est ».
- **Mention obligatoire** en pied du rapport visiteur et dans l'email cabinet, indiquant que le document ne constitue pas un conseil personnalisé.

### RGPD

- **Consentement explicite obligatoire** avant la moindre transmission (case à cocher non pré-cochée).
- **Durée de conservation** : 12 mois maximum, mentionnée au visiteur avant la capture.
- **Désinscription sur simple demande** à l'adresse de votre cabinet.
- Les leads sont stockés localement dans une base SQLite que **vous contrôlez** (pas de SaaS tiers qui détient vos prospects).

## Bénéfices côté cabinet

| Avant | Avec PATRIMO Lead Capture |
|---|---|
| 1 à 2 contacts spontanés par mois, qualité variable | 3 à 5 leads qualifiés avec contexte structuré |
| RDV de découverte « à froid », parfois sans matière | RDV préparés avec angle d'entrée et points d'attention |
| Aucune trace centralisée des prospects entrants | Base locale des leads, exportable, sous votre contrôle |
| Ressort le téléphone et le bouche-à-oreille | Workflow inbound qui tourne 24/7 sans intervention |

## Aspects techniques *(pour votre DSI ou un freelance)*

Stack ouverte, code public, hébergeable où vous voulez. Personnalisation par fichier de configuration, sans toucher au code.

**Stack**
- Python 3.12 · Streamlit (UI) · Anthropic Claude (rapport et brief LLM) · Resend (email transactionnel) · SQLite (persistance leads)
- Architecture multi-tenant : un fichier YAML par cabinet (`tenants/<cabinet>.yaml`) contient le branding, les 10 questions, les paramètres de scoring et les templates de rendu.
- Repo public : [github.com/C-IZAL/patrimo-lead-capture](https://github.com/C-IZAL/patrimo-lead-capture)

**Personnaliser pour votre cabinet (≈ 15 minutes)**

Éditer `tenants/cabinet-cgp.yaml` :
- `branding.nom_cabinet`, `baseline`, `accroche`, `email_cabinet_dest`, `calendly_url` — votre identité et l'adresse qui reçoit les briefs.
- `questions` — les 10 questions du parcours (énoncés, options, types). Le moteur supporte choix unique, choix multiple, texte libre.
- `parametres_scoring` — les 3 critères qui déterminent la chaleur d'un lead (chaud / tiède / froid). Le scoring est interne, jamais affiché au visiteur.
- `template_rapport` et `template_brief` — le ton et la structure des rendus.

**Lancer en local**

```bash
git clone https://github.com/C-IZAL/patrimo-lead-capture.git
cd patrimo-lead-capture
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # renseigner ANTHROPIC_API_KEY et RESEND_API_KEY
streamlit run app.py
```

**Déploiement Streamlit Cloud (≈ 5 minutes)**

1. Connecter le repo à [share.streamlit.io](https://share.streamlit.io).
2. Renseigner les secrets root-level : `ANTHROPIC_API_KEY`, `RESEND_API_KEY`, `CABINET_EMAIL_DEST`.
3. L'app est disponible sur une URL stable de type `<slug>.streamlit.app`.

**Outils CLI fournis**

```bash
# Rejouer le scoring des 5 profils canoniques (vérification rapide après modif YAML)
python -m lead_capture_engine.smoke_test

# Rejouer les leads dont l'envoi email a échoué (mode dégradé Resend)
python -m lead_capture_engine.replay_failed
```

---

## Modèle commercial

Forfait de setup facturé une fois (paramétrage + déploiement + 1ʳᵉ itération du parcours). Le code et les leads vous appartiennent. Pas d'abonnement, pas de royalties par lead.

📧 Contact : [corentin.izal.pro@gmail.com](mailto:corentin.izal.pro@gmail.com)
