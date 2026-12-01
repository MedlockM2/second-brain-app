---
id: TASK-643
title: >-
  Importer une vidéo YouTube sans sous-titres selon le benchmark validé
  (TASK-642)
status: Done
assignee: []
created_date: '2026-11-27 18:16'
updated_date: '2026-12-01 10:43'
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
- [x] #1 Une vidéo YouTube publique sans sous-titres suit, jusqu'à la transcription, le chemin décidé dans le README de TASK-642, au lieu d'échouer avec `transcripts_disabled` ; ce chemin existe dans le code et est branché au worker YouTube
- [x] #2 Une vidéo avec sous-titres suit le chemin que le README de TASK-642 lui attribue
- [x] #3 Chaque appel au nouveau fournisseur est admis puis réglé sur le budget bêta à son coût réel, et ses prix figurent dans `pricing_config_service.py`
- [x] #4 Un échec du nouveau chemin fait échouer le job avec un code d'échec existant, sans raison détaillée pour l'utilisateur ; le détail reste dans `error_metadata` et les logs
- [x] #5 Un run réel du fournisseur choisi, lancé depuis le poste de l'agent sur au moins une vidéo aux sous-titres désactivés, est consigné dans les notes : statut, durée, coût
- [x] #6 Les identifiants et secrets du fournisseur sont déclarés dans Terraform et le secret runtime de dev ; `ruff`, `mypy` et `terraform validate` sont propres
- [x] #7 La section YouTube de `docs/INGESTION_WORKERS_PROVIDERS.md` décrit le nouveau chemin et ne dit plus qu'il n'existe aucun repli
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-12-01 — Implémenté selon la décision du README de TASK-642 (`owner_decision: ok`) : titan, puis Deepgram.

**Chemin** (`youtube_ingestion_worker.py`) :
- Quand starvibe répond `apify_transcripts_disabled` (ou `apify_empty_transcript`), `_on_captions_disabled` ferme son run au coût mesuré (une ligne d'erreur ne coûte rien) et garde de sa ligne le titre, la chaîne, la miniature, la description et la durée de la vidéo.
- Il lance ensuite `titan_network~titan-youtube-audio` (`ApifyActorKind.YOUTUBE_AUDIO`, `replace_active_run=True`), réservé pour ⌈min × 1,2 / 10⌉ résultats de 10 Mo.
- Au callback, `_on_audio_callback` règle le run à son coût mesuré. `_transcribe_audio` décrit la vidéo sur le job, passe le lien MP3 à `gate_audio_transcription`, puis à Deepgram en `pull_with_push_fallback`.
- Si un run ne livre aucun audio, une 2e tentative est lancée. Ensuite, le job échoue en `NO_TRANSCRIPT_AVAILABLE` (`apify_audio_unavailable`), avec l'erreur de l'acteur dans `provider_detail`. Une vidéo sans parole échoue en `NO_SPEECH_DETECTED` côté Deepgram.
- Une vidéo avec sous-titres reste sur starvibe, sans changement.

**Barème** : `titan_network~titan-youtube-audio` à 0,00005 $ par résultat (10 Mo). Deepgram nova-3 passe à 0,0052 $/min en `language=multi`, dans un commit séparé qui couvre tous les appels Deepgram.

**Configuration** : `APIFY_YOUTUBE_AUDIO_ACTOR_ID` est déclaré dans Terraform (`lambda_workers.tf`, worker `youtube_ingestion`) et dans `.env.example`. Aucun nouveau secret : le jeton est `APIFY_YOUTUBE_API_TOKEN`, déjà présent dans `media-summarizer-runtime-dev`.

**AC #5** : des runs réels de titan, avec l'entrée exacte du worker (`startUrls`, `storageType: apify`), ont été lancés depuis le poste de l'agent le 2026-12-01 sur 5 vidéos aux sous-titres désactivés :

| Vidéo | Statut | Durée | Coût |
| --- | --- | --- | --- |
| Pub de 12 s | `completed` | 65 s | 0,00005 $ |
| Short de 61 s | `completed` | 119 s | 0,00005 $ |
| Conférence de 5 min | `completed` | 119 s | 0,00005 $ |
| Conférence de 9 min | `completed` | 118 s | 0,00005 $ |
| Conférence de 44 min (37 Mo) | `completed` | 146 s | 0,0002 $ |

Deepgram a lu ces liens en mode `pull` (TASK-642 §3.1).

**Vérifié** : `ruff` et `mypy` propres sur les fichiers touchés, `terraform validate` OK sur `envs/dev`. `_parse_apify_transcript`, `_video_from_error_row`, `_audio_url` et `_audio_billing_units` ont été exécutés sur les vraies réponses de starvibe et de titan enregistrées pendant le benchmark : détection de « sans sous-titres », métadonnées de la vidéo et lien MP3 corrects.

**Hors de portée de l'agent** : le déploiement et le parcours de bout en bout sur `dev` (voir la note à l'owner dans la description).
<!-- SECTION:NOTES:END -->
