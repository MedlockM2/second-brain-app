---
id: TASK-643
title: >-
  Importer une vidéo YouTube sans sous-titres selon le benchmark validé
  (TASK-642)
status: To Do
assignee: []
created_date: '2026-11-27 18:16'
labels:
  - backend
  - ingestion
  - youtube
dependencies:
  - TASK-642
references:
  - docs/INGESTION_WORKERS_PROVIDERS.md
  - media_summarizer/workers/youtube_ingestion_worker.py
  - media_summarizer/core/services/pricing_config_service.py
  - docs/BETA_BUDGET_REPORTING.md
priority: medium
type: feature
ordinal: 242000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

Une vidéo YouTube publique dont les sous-titres sont désactivés échoue toujours à l'import. Le seul chemin YouTube est un acteur Apify qui renvoie les sous-titres, sans aucun repli vers l'audio. Le 26 novembre 2026, une testeuse bêta a ainsi perdu un import (`MEDIA_UNAVAILABLE`, `actor_error_category: transcripts_disabled`).

**Décision de l'owner (2026-11-27) : une vidéo YouTube publique sans sous-titres doit être importée et transcrite.**

## Ce qu'il faut construire

Lire `docs/research/task-642-*/README.md`. Le champ `Decision` de la section `Owner Validation` donne la décision finale de l'owner et l'architecture à suivre, y compris les fichiers complémentaires qu'il cite (`complement-response-*.md`). Si cette décision diffère de la recommandation initiale du README, c'est la décision qui s'applique.

## Note à l'owner (hors AC)

Après le déploiement sur `dev`, enregistrer depuis l'app une vidéo YouTube publique aux sous-titres désactivés, une vidéo de plus de 30 minutes et un Short. Vérifier la transcription, le titre, la miniature et le coût enregistré dans `beta_budget-dev`.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Une vidéo YouTube publique sans sous-titres suit, jusqu'à la transcription, le chemin décidé dans le README de TASK-642, au lieu d'échouer avec `transcripts_disabled` ; ce chemin existe dans le code et est branché au worker YouTube
- [ ] #2 Une vidéo avec sous-titres suit le chemin que le README de TASK-642 lui attribue
- [ ] #3 Chaque appel au nouveau fournisseur est admis puis réglé sur le budget bêta à son coût réel, et ses prix figurent dans `pricing_config_service.py`
- [ ] #4 Un échec du nouveau chemin fait échouer le job avec un code d'échec existant, sans raison détaillée pour l'utilisateur ; le détail reste dans `error_metadata` et les logs
- [ ] #5 Un run réel du fournisseur choisi, lancé depuis le poste de l'agent sur au moins une vidéo aux sous-titres désactivés, est consigné dans les notes : statut, durée, coût
- [ ] #6 Les identifiants et secrets du fournisseur sont déclarés dans Terraform et le secret runtime de dev ; `ruff`, `mypy` et `terraform validate` sont propres
- [ ] #7 La section YouTube de `docs/INGESTION_WORKERS_PROVIDERS.md` décrit le nouveau chemin et ne dit plus qu'il n'existe aucun repli
<!-- AC:END -->
