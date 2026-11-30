---
id: TASK-648
title: >-
  Signaler chaque jour, dans le tri des retours beta, les liens refusés et les
  imports en échec
status: To Do
assignee: []
created_date: '2026-11-30 16:08'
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
- [ ] #1 Un script de collecte existe sous `scripts/`, prend au minimum l'environnement, le profil AWS, une fenêtre en heures et un fichier d'ids à ignorer, et écrit du JSON sur la sortie standard
- [ ] #2 Lancé contre `dev`, le script renvoie les refus de lien des logs de l'API et les jobs `failed` de `processing_jobs-dev` de la fenêtre ; vérifié par une exécution réelle, avec ses comptes cités dans les notes de la tâche
- [ ] #3 Le JSON ne contient que les champs sur liste blanche (id, date, plateforme, hôte, forme du chemin, code d'échec, étape) : aucun id utilisateur, e-mail, URL complète, titre ni message libre ; vérifié en relisant la sortie de l'exécution réelle
- [ ] #4 Les ids présents dans le fichier d'ids à ignorer sont absents de la sortie
- [ ] #5 `.claude/agents/feedback-triage.md` a une phase qui lance ce script, regroupe par (plateforme ou hôte, forme de chemin, code d'échec), rapporte chaque groupe et délègue un correctif de code à `task-ingestion`, et alimente les ids à ignorer depuis le registre et les branches `feedback/*`
- [ ] #6 L'en-tête de `scripts/testflight_triage.sh` décrit cette seconde source et ses prérequis (profil AWS)
- [ ] #7 `ruff` et `mypy` sont propres sur le script
<!-- AC:END -->
