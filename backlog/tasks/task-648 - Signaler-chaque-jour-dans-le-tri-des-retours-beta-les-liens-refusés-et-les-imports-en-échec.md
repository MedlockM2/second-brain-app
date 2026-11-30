---
id: TASK-648
title: >-
  Signaler chaque jour, dans le tri des retours beta, les liens refusés et les
  imports en échec
status: Done
assignee: []
created_date: '2026-11-30 16:08'
updated_date: '2026-11-30 20:06'
labels:
  - tooling
  - triage
  - ingestion
dependencies: []
references:
  - media_summarizer/api/endpoints/media.py
  - scripts/testflight_feedback.py
  - scripts/testflight_triage.sh
  - .claude/agents/feedback-triage.md
  - docs/INGESTION_WORKERS_PROVIDERS.md
priority: medium
type: feature
ordinal: 244000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

Le 24 novembre 2026, un testeur a partagé un lien Facebook (`/share/<code>/`) que le serveur a refusé, alors que l'acteur Apify des posts sait le lire. On ne l'a découvert qu'une semaine plus tard, par hasard, en écrivant un rapport d'usage. Le testeur n'a rien signalé.

Depuis la décision de l'owner du 2026-11-30, un lien n'est plus refusé pour sa forme, seulement pour sa sécurité (`classifiers.py::_web_page`, `docs/INGESTION_WORKERS_PROVIDERS.md` section Article). Un import peut toutefois encore échouer : page de connexion ou de consentement (`SOURCE_ACCESS_BLOCKED`), média indisponible, vidéo sans sous-titres, fournisseur en panne… L'utilisateur ne voit qu'une carte « Échec de l'import ». Ces échecs doivent remonter à l'owner **le jour même**, pour qu'une nouvelle forme de lien ou un fournisseur cassé se voie en un jour, pas par hasard.

## Quoi

Ajouter une seconde source au tri quotidien (`scripts/testflight_triage.sh` → `.claude/agents/feedback-triage.md`), à côté des retours App Store Connect :

1. **Un script de collecte**, sur le modèle de `scripts/testflight_feedback.py`, qui lit sur une fenêtre donnée :
   - les refus de lien : événements `media.ingest.unsupported_url` du groupe CloudWatch `/aws/lambda/media-summarizer-api-<env>` (champs `url_host`, `url_path`, rétention 14 jours) ;
   - les imports en échec : `processing_jobs-<env>` avec `job_status = failed` (`error_code`, `error_step`, `source_platform`, `created_at`, `id`).
   
   Il ne sérialise que des champs sur liste blanche : identifiant (id du job, ou pointeur de l'événement de log), date, plateforme, hôte, **forme** du chemin (segments variables remplacés, ex. `/share/<code>/`), code d'échec, étape. Jamais d'id utilisateur, d'e-mail, d'URL complète, de titre ni de `error_message` libre : le dépôt est public, et la règle « aucune identité de testeur » du tri s'applique. L'id du job suffit pour retrouver le détail dans `-dev`.
2. **Une phase du tri** qui lance ce script, regroupe par (plateforme ou hôte, forme de chemin, code d'échec), et met chaque groupe dans le rapport avec son nombre, ses dates et un diagnostic. Quand le groupe relève du code, le correctif est délégué à `task-ingestion` comme un retour backend, avec le même go/no-go de l'owner. La déduplication est ancrée sur les ids, comme pour les feedbacks (registre `docs/testflight-feedback-log.md` + branches `feedback/*`), jamais sur une date de dernier run.

L'environnement des testeurs est `dev` (`AWS_PROFILE=second-brain-app`, `eu-west-3`) : `prod` n'a jamais servi de trafic.

## Note pour l'owner (hors critères)

Lancer une fois `./scripts/testflight_triage.sh --dry-run --no-deliver` pour voir la nouvelle section du rapport.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Un script de collecte existe sous `scripts/`, prend au minimum l'environnement, le profil AWS, une fenêtre en heures et un fichier d'ids à ignorer, et écrit du JSON sur la sortie standard
- [x] #2 Lancé contre `dev`, le script renvoie les refus de lien des logs de l'API et les jobs `failed` de `processing_jobs-dev` de la fenêtre ; vérifié par une exécution réelle, avec ses comptes cités dans les notes de la tâche
- [x] #3 Le JSON ne contient que les champs sur liste blanche (id, date, plateforme, hôte, forme du chemin, code d'échec, étape) : aucun id utilisateur, e-mail, URL complète, titre ni message libre ; vérifié en relisant la sortie de l'exécution réelle
- [x] #4 Les ids présents dans le fichier d'ids à ignorer sont absents de la sortie
- [x] #5 `.claude/agents/feedback-triage.md` a une phase qui lance ce script, regroupe par (plateforme ou hôte, forme de chemin, code d'échec), rapporte chaque groupe et délègue un correctif de code à `task-ingestion`, et alimente les ids à ignorer depuis le registre et les branches `feedback/*`
- [x] #6 L'en-tête de `scripts/testflight_triage.sh` décrit cette seconde source et ses prérequis (profil AWS)
- [x] #7 `ruff` et `mypy` sont propres sur le script
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`).

## Ce qui a été fait
- **`scripts/triage_ingestion_failures.py`**
  - Arguments : `--env` (dev), `--profile` (second-brain-app), `--region` (eu-west-3), `--since-hours` (168), `--skip-ids-file`, `--indent`. Le JSON sort sur stdout, un résumé sur stderr, et le script sort en non-zéro, avec la cause, si le contrôle échoue.
  - **Liens refusés** : lus via Logs Insights. `filter-log-events` avec un motif JSON renvoyait 0, car la Lambda préfixe chaque ligne JSON. La fenêtre est bornée à la rétention de 14 jours.
  - **Imports en échec** : `Query` sur `status-index` de `processing_jobs-<env>`, sans scan. Seuls `id, created_at, source_platform, source_url, error_code, error_step` sont demandés, et `source_url` sert uniquement à calculer l'hôte et la forme du chemin, sans être émis.
  - **Champs émis** : `kind`, `id`, `date`, `platform`, `host`, `path_shape`, `error_code`, `step`.
  - **Forme du chemin** : un segment n'est gardé que s'il est un mot court en minuscules (`share`, `watch`, `wiki`). Sinon il devient `<code>`, `<slug>` (avec séparateurs, ce qui couvre les titres) ou `<handle>` (`@…`).
  - **Id d'un lien refusé** : `req-<request_id>` de la ligne de log, et non `@ptr`. Constaté en exécution réelle : `@ptr` change d'une requête Insights à l'autre et ne pouvait donc pas servir à la déduplication. En repli, une empreinte du flux et de l'horodatage.
- **`.claude/agents/feedback-triage.md`**
  - nouvelle Phase 1b : lancement du script ; un échec du contrôle est rapporté à part et n'arrête pas les feedbacks ;
  - regroupement mécanique par (plateforme, ou hôte si absente ou `web` ; forme du chemin ; code d'échec), avec nombre, dates, étape et diagnostic ;
  - trois sorties : branche `task-ingestion` avec lignes `Ingestion-Id:`, tâche backlog proposée, ou `no-action` ;
  - Phase 0 : les ids à ignorer viennent du registre et des lignes `Ingestion-Id:` des branches `feedback/*`, dans le même fichier que les feedbacks ;
  - Phases 2, 5, 6 et 7 complétées (règle du silence, consignes au sous-agent, section du rapport, ligne de synthèse).
- **Pour que la déduplication tienne après une décision** :
  - `feedback-decisions.md` inscrit une ligne par `Ingestion-Id` au registre ;
  - `docs/testflight-feedback-log.md` reçoit la table « Signaux d'ingestion tranchés », vide pour l'instant.
- **`scripts/testflight_triage.sh`** :
  - l'en-tête décrit les deux sources et le prérequis AWS (profil `second-brain-app`, droits Logs Insights et DynamoDB) ;
  - un contrôle non bloquant du profil prévient au lancement si les identifiants sont inutilisables, sans afficher d'identité.

## Vérifié
- **Exécution réelle contre dev**, `--since-hours 168` : 1 lien refusé (`www.facebook.com`, `/share/<code>/`, `UNSUPPORTED_URL`, le 26/11) et 3 imports en échec :
  - `youtube` `/watch` `MEDIA_UNAVAILABLE` à l'étape `youtube_ingestion` ;
  - 2 × `web` `www.weezevent.com` `/<code>` `NOT_AN_ARTICLE_PAGE` à l'étape `article_extraction`.
- **Relecture de la sortie** : clés d'élément limitées à la liste blanche. Aucune occurrence de `http://`/`https://`, de `?`, de `user_id`, `email`, `title` ni `error_message`.
- **Déduplication** : deux exécutions successives donnent les mêmes ids. Avec un fichier ignorant 2 des 4 ids (dont le lien refusé), la sortie passe à 0 refus et 2 échecs, `skipped_count` vaut 2, et aucun id ignoré n'apparaît.
- `ruff` et `mypy` sont propres sur le script ; `bash -n` est propre sur le lanceur.

## Pour l'owner
Lancer une fois `./scripts/testflight_triage.sh --dry-run --no-deliver` pour voir la nouvelle section. Je ne l'ai pas lancé : ce run démarre un agent Claude complet.
<!-- SECTION:NOTES:END -->
