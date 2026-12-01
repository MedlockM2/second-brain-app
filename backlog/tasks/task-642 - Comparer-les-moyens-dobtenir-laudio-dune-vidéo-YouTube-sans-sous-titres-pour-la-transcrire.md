---
id: TASK-642
title: >-
  Comparer les moyens d'obtenir l'audio d'une vidéo YouTube sans sous-titres
  pour la transcrire
status: Done
assignee: []
created_date: '2026-11-27 18:16'
updated_date: '2026-12-01 10:38'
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
- [x] #1 `docs/research/task-642-youtube-audio-sans-sous-titres/README.md` existe, avec `owner_decision: pending` dans son front-matter et les sections `Owner Validation` et `Recommendation`
- [x] #2 Au moins 3 solutions sont comparées, dont au moins 2 acteurs Apify, sur : taux de succès, nature de ce qui est renvoyé (URL audio, fichier, transcription), latence, prix par vidéo et par minute, risque de maintenance de l'acteur
- [x] #3 De vrais runs sur au moins 5 vidéos YouTube publiques aux sous-titres désactivés, dont un Short et une vidéo de plus de 30 minutes, sont consignés : solution, statut, durée, coût mesuré
- [x] #4 Le README dit si l'audio obtenu peut être transmis à Deepgram tel quel ou doit être poussé, et vérifie ce point sur au moins un run
- [x] #5 Le README estime le coût d'un import complet (obtention de l'audio et transcription) au barème du budget bêta, pour une vidéo de 5 minutes et une de 60 minutes
- [x] #6 Le README recommande dans quels cas le nouveau chemin s'applique par rapport à la voie actuelle par les sous-titres, et ce que devient un échec de ce chemin
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`) : benchmark non lancé, la tâche reste en To Do. Aucun fichier produit.

Ce qui bloque : les AC #3 et #4 exigent de vrais runs. Il faut au moins 5 vidéos YouTube sans sous-titres, dont un Short et une vidéo de plus de 30 min, sur au moins 3 solutions dont 2 acteurs Apify, plus au moins une transcription Deepgram. Ces runs sont payants : ils sont facturés aux comptes Apify et Deepgram de l'owner. L'agent ne dépense pas sur ces comptes sans un accord explicite donné en conversation. Un benchmark sans ces runs ne répondrait pas à la question posée.

Ordre de grandeur, non vérifié : une quinzaine de runs Apify, entre quelques dixièmes de cent et quelques cents chacun selon l'acteur, plus environ 60 à 90 min de Deepgram à 0,0048 $/min (tarif cité dans le README de task-126). Le total reste vraisemblablement sous 5 $.

Ce qu'il faut de l'owner : un accord explicite pour ces dépenses, avec un plafond (par exemple 5 $), puis relancer la tâche. Optionnel : fournir des URL de vidéos publiques aux sous-titres désactivés, dont celle de la testeuse du 26 novembre si elle est encore en ligne.

2026-12-01 — Benchmark produit, mode initial : `docs/research/task-642-youtube-audio-sans-sous-titres/README.md`, avec `owner_decision: pending`. **La recommandation attend la validation de l'owner.** La tâche reste To Do.

L'owner a autorisé les runs payants et a choisi de rester sur Apify ; Supadata et le proxy résidentiel sont écartés. Au total, 31 runs Apify et 3 appels Deepgram, le 2026-12-01 :
- 4 acteurs comparés : codepoetry (transcription IA), johnvc, datapipe et marielise (audio), plus l'acteur de production starvibe comme témoin ;
- 5 vidéos confirmées `transcripts_disabled` par starvibe : celle de la testeuse, un Short, deux conférences en chinois et une conférence grecque de 44 min.

Résultat :
- codepoetry réussit 5 fois sur 5, pour 0,012 $/min transcrite ;
- les acteurs audio sont bloqués par YouTube : johnvc 3 sur 5, datapipe 1 sur 5, marielise 0 sur 4 ;
- Deepgram lit en mode `pull` les liens signés du key-value store Apify, sans qu'on lui envoie le fichier.

Recommandation : enchaîner codepoetry quand starvibe répond « sous-titres désactivés », avec un garde-fou « pas de parole » à 40 caractères par minute de vidéo, car Whisper invente un texte sur les vidéos sans parole. La vidéo de la testeuse est une publicité sans parole.

Dépense : 0,89 $ sur Apify et environ 0,04 $ sur Deepgram, sous le plafond de 1,20 $ fixé pendant le run.

À signaler à l'owner : les cinq jetons Apify mènent au même compte, sur le plan gratuit plafonné à 5 $ par mois. Il reste 0,88 $ jusqu'au 2026-12-08, pour toutes les plateformes réunies.

2026-12-01, second tour — L'owner a jugé la première recommandation trop chère (codepoetry, 0,72 $ pour 60 min) et a demandé une solution moins chère. Le README a été réécrit ; `owner_decision` reste à `pending`.

Le store Apify a été passé au crible du prix : 251 acteurs, 10 runs de plus.
- `titan_network~titan-youtube-audio` obtient l'audio des 5 vidéos sur 5, pour 0,000005 $/Mo.
- deapi (« busy » ×3), x402farm (502) et coder2077 échouent.

Deepgram lit en mode `pull` les liens de titan. Mais `detect_language` perd une vidéo chinoise où l'orateur glisse de l'anglais (32 mots) ; `language=multi` la transcrit correctement (909 mots).

Nouvelle recommandation : titan, puis Deepgram en mode `pull` avec `language=multi`. Un import revient à 0,026 $ pour 5 min et 0,31 $ pour 60 min, soit 2,3 fois moins que codepoetry. La transcription est réglée sur le compte Deepgram, pas sur le compte Apify gratuit partagé.

Ce second tour a coûté 0,001 $ sur Apify et 0,24 $ sur Deepgram. Total du benchmark : 0,90 $ sur Apify et 0,28 $ sur Deepgram.

2026-12-01 — L'owner a validé en conversation : titan puis Deepgram pour les vidéos sans sous-titres, et `language=multi` pour tous les appels Deepgram. La décision est consignée dans le README (`owner_decision: ok`). Benchmark terminé, TASK-643 débloquée.
<!-- SECTION:NOTES:END -->
