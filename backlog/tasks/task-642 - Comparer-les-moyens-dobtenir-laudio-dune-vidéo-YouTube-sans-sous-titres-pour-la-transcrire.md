---
id: TASK-642
title: >-
  Comparer les moyens d'obtenir l'audio d'une vidéo YouTube sans sous-titres
  pour la transcrire
status: To Do
assignee: []
created_date: '2026-11-27 18:16'
updated_date: '2026-11-30 16:29'
labels:
  - benchmark
  - ingestion
  - youtube
dependencies: []
references:
  - docs/research/task-126-youtube-extraction/README.md
  - docs/INGESTION_WORKERS_PROVIDERS.md
  - media_summarizer/workers/youtube_ingestion_worker.py
  - media_summarizer/workers/facebook_ingestion_worker.py
  - media_summarizer/core/services/pricing_config_service.py
  - docs/BETA_BUDGET_REPORTING.md
priority: medium
type: spike
ordinal: 241000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

L'import YouTube ne passe que par un acteur Apify qui renvoie les sous-titres de la vidéo (benchmark TASK-126, puis TASK-129 et TASK-309). Il n'existe aucun repli : `docs/INGESTION_WORKERS_PROVIDERS.md` dit « no fallback chain: no yt-dlp attempt, no Deepgram audio path ». Une vidéo publique dont les sous-titres sont désactivés échoue donc toujours.

Le 26 novembre 2026, une testeuse bêta a enregistré une telle vidéo. Le job a échoué avec `MEDIA_UNAVAILABLE` à l'étape `youtube_ingestion`, et `error_metadata.actor_error_category: transcripts_disabled`. Elle a supprimé la carte et enregistré une autre vidéo. Sur `dev`, c'est le seul échec parmi les 30 imports YouTube encore conservés.

**Décision de l'owner (2026-11-27) : une vidéo YouTube publique sans sous-titres doit être importée et transcrite.**

## Contraintes connues

- yt-dlp depuis AWS est bloqué par YouTube : « Sign in to confirm you're not a bot », 0 réussite sur 12 en août 2026 (TASK-309).
- Instagram et Facebook obtiennent déjà l'audio par des acteurs Apify, puis le transcrivent avec Deepgram en mode `push`, parce que le CDN de Meta refuse la récupération directe par Deepgram (TASK-636, `facebook_ingestion_worker.py`).
- Tout appel payant est admis puis réglé sur le budget bêta (`docs/BETA_BUDGET_REPORTING.md`). Le coût réel d'un run Apify est le maximum entre `usageTotalUsd` et les événements facturés valorisés (règle de TASK-633).
- TASK-145 a étudié un proxy résidentiel pour TikTok et Instagram ; c'est une piste à réévaluer pour YouTube.

## Question

Quel fournisseur obtient de façon fiable, depuis notre backend, l'audio (ou une transcription) d'une vidéo YouTube publique sans sous-titres, à quel coût, et comment l'intégrer dans la chaîne YouTube actuelle ?
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `docs/research/task-642-youtube-audio-sans-sous-titres/README.md` existe, avec `owner_decision: pending` dans son front-matter et les sections `Owner Validation` et `Recommendation`
- [ ] #2 Au moins 3 solutions sont comparées, dont au moins 2 acteurs Apify, sur : taux de succès, nature de ce qui est renvoyé (URL audio, fichier, transcription), latence, prix par vidéo et par minute, risque de maintenance de l'acteur
- [ ] #3 De vrais runs sur au moins 5 vidéos YouTube publiques aux sous-titres désactivés, dont un Short et une vidéo de plus de 30 minutes, sont consignés : solution, statut, durée, coût mesuré
- [ ] #4 Le README dit si l'audio obtenu peut être transmis à Deepgram tel quel ou doit être poussé, et vérifie ce point sur au moins un run
- [ ] #5 Le README estime le coût d'un import complet (obtention de l'audio et transcription) au barème du budget bêta, pour une vidéo de 5 minutes et une de 60 minutes
- [ ] #6 Le README recommande dans quels cas le nouveau chemin s'applique par rapport à la voie actuelle par les sous-titres, et ce que devient un échec de ce chemin
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`) : benchmark non lancé, la tâche reste en To Do. Aucun fichier produit.

Ce qui bloque : les AC #3 et #4 exigent de vrais runs. Il faut au moins 5 vidéos YouTube sans sous-titres, dont un Short et une vidéo de plus de 30 min, sur au moins 3 solutions dont 2 acteurs Apify, plus au moins une transcription Deepgram. Ces runs sont payants : ils sont facturés aux comptes Apify et Deepgram de l'owner. L'agent ne dépense pas sur ces comptes sans un accord explicite donné en conversation. Un benchmark sans ces runs ne répondrait pas à la question posée.

Ordre de grandeur, non vérifié : une quinzaine de runs Apify, entre quelques dixièmes de cent et quelques cents chacun selon l'acteur, plus environ 60 à 90 min de Deepgram à 0,0048 $/min (tarif cité dans le README de task-126). Le total reste vraisemblablement sous 5 $.

Ce qu'il faut de l'owner : un accord explicite pour ces dépenses, avec un plafond (par exemple 5 $), puis relancer la tâche. Optionnel : fournir des URL de vidéos publiques aux sous-titres désactivés, dont celle de la testeuse du 26 novembre si elle est encore en ligne.
<!-- SECTION:NOTES:END -->
