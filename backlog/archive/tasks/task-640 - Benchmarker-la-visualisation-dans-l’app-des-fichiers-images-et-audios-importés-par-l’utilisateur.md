---
id: TASK-640
title: >-
  Benchmarker la visualisation dans l’app des fichiers, images et audios
  importés par l’utilisateur
status: To Do
assignee: []
created_date: '2026-11-27 17:42'
labels:
  - benchmark
  - mobile
  - web
  - backend
  - ui
  - ux
dependencies: []
documentation:
  - packages/core/src/types/upload.ts
  - docs/research/task-343-document-page-render/README.md
  - docs/CANONICAL_MEDIA_API_CONTRACT.md
  - mobile-design-mockups/web_app_owner_direction/README.md
priority: medium
type: spike
ordinal: 239000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

L’owner, le 2026-11-27 : « il faut ajouter des visualiseurs pour les fichiers et images importés par l’user. Ainsi quand il importe une image il peut la visualiser directement depuis l’app. Pareil pour un fichier pdf, docx etc (voir tous les types compatibles à l’import). Pareil pour une note audio il faut pouvoir la réécouter dans l’app. »

Aujourd’hui, un média importé se lit uniquement sous forme de texte : transcript, texte extrait ou résultat d’OCR, servi par `GET /api/media/{id}/raw-content`. Le fichier lui-même reste inaccessible. Pour un média issu d’une URL, le titre de la page Média rouvre la source (`resolveSourceLink`, `mobile/src/components/CompletedDetailView.tsx`). Pour un import, ce titre ne fait rien, puisque l’import n’a pas de `source_url`.

Ce benchmark répond à la question du *comment*. Le besoin, lui, est acquis. Plusieurs choix techniques restent ouverts et chacun a une contrainte connue. C’est pour cela que le benchmark précède le code.

## Faits établis, à ne pas redécouvrir

- **Formats acceptés à l’import** : la liste fait foi dans `packages/core/src/types/upload.ts`, qui reprend le backend.
  - Documents : pdf, docx, pptx, xlsx.
  - Textes : txt, text, md, markdown, rtf.
  - Images : jpg, jpeg, png, tiff, tif, bmp, heif, heic.
  - Audios : mp3, m4a, aac, ogg, opus, wav, flac, webm.
  - L’audio partagé accepte aussi `audio/amr` (`media_summarizer/api/endpoints/media.py`).
- **L’original est conservé** et n’expire pas.
  - Document : bucket `documents`, clé `{job_id}/{file_name}`.
  - Audio importé : bucket `audio`, clé `{job_id}.{ext}`.
  - Vocal partagé : `shared-audio/{user_id}/{hash}.{ext}`.
  - Vocaux d’une conversation WhatsApp (task-606) : `shared-audio/{user_id}/conversation/{hash}/{index}.{ext}`.
  - Seul le préfixe `uploads/` (staging) expire (`infrastructure/terraform/modules/platform/s3.tf`).
- **Aucune route ne sert l’original au client.** Les seuls GET présignés existants servent à la sonde de durée et aux rapports de bug.
- **Un import direct est propre à un compte.** Aucun autre compte ne lit ses objets, et la suppression du compte les purge sans condition (`account_deletion_service._purge_media_objects`).
- **Il n’y a ni ffmpeg ni LibreOffice dans l’image Lambda arm64.**
  - La sonde de durée audio est écrite « without an ffmpeg dependency ».
  - task-343 §3.4 établit qu’aucun LibreOffice n’existe pour AL2 aarch64.
  - task-343 a en revanche validé les captures de page LlamaParse (`full_page_screenshot`) pour PDF, DOCX et PPTX : c’est le mécanisme de couverture retenu par l’owner.
- **Les enregistrements n’ont pas tous le même format.** La note vocale mobile est en m4a (`mobile/src/components/AudioNoteRecorder.tsx`). Le web enregistre en webm/opus, sinon en m4a ou en ogg (`web/src/components/AudioNoteRecorder.tsx`). Un vocal WhatsApp est en opus.
- **Le PDF derrière un lien partagé** (TASK-639) est importé comme un document : il a donc à la fois une URL d’origine et un fichier conservé.

## Ce que le benchmark doit trancher

1. **Inventaire.** Pour chaque point d’entrée qui conserve un fichier, donner :
   - où vit l’original et sous quel `Content-Type` S3 réellement stocké (vérifié sur des objets `-dev`) ;
   - comment le retrouver à partir du `media_item_id`.

   Points d’entrée : fichier importé, photo caméra ou galerie, fichier ou image partagés depuis une autre app, note vocale enregistrée (mobile et web), vocal partagé, conversation WhatsApp, PDF d’un lien.
2. **Transport.** Comment le client obtient les octets : GET présigné S3, proxy ou CloudFront signé. À préciser :
   - durée de validité face à un audio de 250 MB écouté longtemps ;
   - requêtes Range et `Content-Disposition` ;
   - contrôle de propriété.

   Une éventuelle route se place sous `/api/media/*`, jamais sous `/api/v1/` (AGENTS.md, « Do NOT touch »).
3. **Matrice format × plateforme (iOS, Android, web).** Pour chaque format accepté : afficher ou lire nativement, passer par une bibliothèque, produire un dérivé de lecture côté serveur, ou ouvrir dans une autre app. Les cas suivants appellent une réponse explicite :
   - le PDF sur Android, où la WebView ne rend pas les PDF ;
   - DOCX, PPTX et XLSX sur Android et sur le web, faute de lecteur natif ;
   - HEIC, HEIF et TIFF dans Chrome et Firefox, et TIFF sur Android ;
   - opus, ogg, webm et amr sur iOS (AVPlayer) et dans Safari : les vocaux WhatsApp et les notes enregistrées sur le web sont concernés.

   Tout lecteur tiers qui reçoit une URL du fichier (Office Online, Google Docs viewer…) doit être qualifié sur la confidentialité avant tout autre critère. Toute dépendance native doit être qualifiée sur l’image arm64 AL2, avec le précédent Pillow de `pyproject.toml`.
4. **Fichiers texte (txt, md, rtf).** Le texte figure déjà dans l’onglet Lecture. Dire si un lecteur de l’original apporte quelque chose, ou si un accès « ouvrir / partager le fichier » suffit.
5. **Partager ou ouvrir dans une autre app.** Ce peut être un complément ou un repli, par exemple pour la bureautique sur Android.
6. **Expérience.** À couvrir :
   - le point d’entrée sur la page Média (titre aujourd’hui inerte, couverture, onglet Lecture, lecteur audio intégré) ;
   - les contrôles audio nécessaires ;
   - le zoom sur une image ;
   - les vocaux d’une conversation, chacun lisible à sa place ;
   - l’état « fichier encore en cours d’envoi » (task-603) ;
   - l’état « fichier indisponible », sans expliquer de cause technique à l’utilisateur.
7. **Coût et livraison.** À chiffrer :
   - stockage des dérivés et transfert sortant ;
   - aucun débit de quota ;
   - purge des dérivés avec le média et avec le compte ;
   - livraison en OTA ou exigence d’un nouveau build (module natif Expo SDK 55).

## Hors périmètre

- Les images des posts Instagram ou Facebook (non importées par l’utilisateur).
- La synchronisation transcript ↔ audio : elle peut être proposée comme suite, sans être recommandée ici.
- L’édition des fichiers.
- Tout mécanisme de compatibilité : rien n’est en production (AGENTS.md).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `docs/research/task-640-visualiseurs-fichiers-importes/README.md` existe avec `owner_decision: pending` en front-matter et une section `Owner Validation` dont les champs Decision et Validated at sont vides ; la tâche reste à To Do.
- [ ] #2 L’inventaire couvre chaque point d’entrée qui conserve un fichier (import, photo, partage de fichier ou d’image, note vocale mobile et web, vocal partagé, conversation WhatsApp, PDF d’un lien) avec bucket, clé, Content-Type réellement stocké vérifié sur des objets `-dev`, et la façon de le retrouver depuis le `media_item_id`.
- [ ] #3 Le mode de transport est recommandé avec sa durée de validité, le support des requêtes Range, le contrôle de propriété et l’emplacement de la route sous `/api/media/*` ; aucun objet ni bucket n’est rendu public.
- [ ] #4 Une matrice couvre chaque format de `packages/core/src/types/upload.ts` plus amr sur iOS, Android et web ; chaque case donne une solution ou une exclusion argumentée, chaque affirmation de support cite son URL et sa date de consultation.
- [ ] #5 PDF sur Android, bureautique sur Android et web, HEIC/HEIF/TIFF sur le web, et opus/ogg/webm/amr sur iOS et Safari ont chacun une réponse explicite ; toute dépendance native serveur est qualifiée contre l’image arm64 AL2, et tout lecteur tiers recevant une URL du fichier est qualifié sur la confidentialité.
- [ ] #6 Au moins trois directions d’expérience sont livrées sous `mobile-design-mockups/visualiseurs_fichiers_importes/`, chacune avec un `code.html` autonome et un `screen.png`, montrant le point d’entrée sur la page Média, une image, un document et le lecteur audio, rendues à 414x896 et à 320 pt de large.
- [ ] #7 La direction recommandée est aussi maquettée pour le web, conformément à `mobile-design-mockups/web_app_owner_direction/README.md`.
- [ ] #8 Les états chargement, fichier en cours d’envoi (task-603), fichier indisponible et vocal dans une conversation sont décrits ; aucun état n’expose de cause technique à l’utilisateur.
- [ ] #9 Le README chiffre le coût par fichier (dérivés, stockage, transfert), confirme l’absence de débit de quota, décrit la purge des dérivés avec le média et le compte, et dit si la livraison passe en OTA ou exige un build.
- [ ] #10 Le README formule une recommandation unique, un repli, et indique si l’implémentation tient en une tâche ou doit être découpée.
<!-- AC:END -->
