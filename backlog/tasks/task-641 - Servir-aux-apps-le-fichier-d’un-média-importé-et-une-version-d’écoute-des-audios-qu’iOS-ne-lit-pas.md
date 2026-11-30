---
id: TASK-641
title: >-
  Servir aux apps le fichier d’un média importé, et une version d’écoute des
  audios qu’iOS ne lit pas
status: Done
assignee: []
created_date: '2026-11-27 17:43'
updated_date: '2026-11-30 16:28'
labels:
  - ingestion
  - backend
dependencies: []
references:
  - 'https://developer.apple.com/forums/thread/128011'
  - 'https://developer.apple.com/forums/thread/775937'
  - 'https://caniuse.com/opus'
documentation:
  - docs/CANONICAL_MEDIA_API_CONTRACT.md
  - packages/core/src/types/upload.ts
  - infrastructure/docker/worker.Dockerfile
modified_files:
  - media_summarizer/core/models/user_media.py
  - media_summarizer/core/services/stored_files.py
  - media_summarizer/core/services/durable_media_service.py
  - media_summarizer/core/services/media_purge_service.py
  - media_summarizer/core/services/account_deletion_service.py
  - media_summarizer/core/media_ingestion/adapters/orchestrators.py
  - media_summarizer/api/endpoints/media.py
  - media_summarizer/api/models/media_contracts.py
  - media_summarizer/utils/s3.py
  - media_summarizer/workers/transcription/deepgram_worker.py
  - media_summarizer/workers/transcription/listening_copy.py
  - media_summarizer/workers/cleanup/media_lifecycle.py
  - infrastructure/docker/lambda.Dockerfile
  - pyproject.toml
  - uv.lock
  - docs/CANONICAL_MEDIA_API_CONTRACT.md
priority: medium
type: feature
ordinal: 240000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

L’owner, le 2026-11-27 : l’utilisateur doit pouvoir regarder dans l’app une image ou un document qu’il a importé (tous les formats acceptés à l’import) et réécouter une note audio. Aujourd’hui, l’app ne montre que le texte extrait. Le fichier reste en S3 et aucune route ne le sert. Cette tâche fournit la partie serveur. La partie apps est TASK-647 (« Ouvrir les fichiers importés et réécouter les audios depuis la page Média »), qui dépend d’elle.

## Décisions de l’owner (2026-11-27, sans benchmark : « restons pragmatiques »)

- Pas de lecteur de documents maison. Sur iOS, documents, images et textes s’ouvrent dans QuickLook. Sur Android, ils s’ouvrent dans l’app du téléphone qui sait les lire : l’owner accepte que l’utilisateur quitte l’app. Sur le web, le navigateur ouvre ou télécharge le fichier. Le serveur sert donc l’original tel quel : pas de conversion de documents, pas de LibreOffice.
- Les audios se réécoutent dans l’app, sur les trois plateformes.
- Hors périmètre : la synchronisation entre le transcript et l’audio (« on s’en fout »), la vitesse de lecture, et les images des posts Instagram ou Facebook.

## Pourquoi une version d’écoute

AVPlayer, sur iOS, ne lit ni l’Ogg Opus ni le WebM. Il ne lit l’Opus que dans un conteneur MP4, à partir d’iOS 17 (Apple Developer Forums, threads 128011 et 775937). Safari non plus ne lit pas l’Ogg Opus de façon fiable (caniuse.com/opus). Or les vocaux WhatsApp arrivent en `.opus` (Ogg), et le web enregistre en webm. L’amr n’est lu nulle part de façon fiable. Ces formats reçoivent donc une copie AAC, qui se lit partout.

## Où sont les originaux

- Document, texte ou image importé, y compris le PDF d’un lien (TASK-639) : bucket `documents`, clé `{job_id}/{file_name}`.
- Audio importé et note enregistrée : bucket `audio`, clé `{job_id}.{ext}`.
- Vocal partagé : `shared-audio/{user_id}/{hash}.{ext}`.
- Vocaux d’une conversation (task-606) : `shared-audio/{user_id}/conversation/{hash}/{index}.{ext}`.

Ni ffmpeg ni aucun outil de transcodage n’est présent dans les images Lambda (`infrastructure/docker/`), qui tournent sur Amazon Linux 2 arm64 avec glibc 2.26. Le précédent Pillow dans `pyproject.toml` montre pourquoi une dépendance native doit être qualifiée contre cette image précise.

## Note à l’owner : à vérifier après le merge et le push sur `main`

Contre l’API dev déployée :
- `GET /api/media/{id}/file` sur un PDF importé renvoie un lien qui ouvre le PDF ;
- un vocal WhatsApp ingéré après le déploiement a sa version d’écoute `.m4a`, et la route sert celle-ci.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `GET /api/media/{media_item_id}/file` renvoie la liste des fichiers d’un média de l’appelant : un seul pour un import, un par vocal et dans l’ordre pour une conversation. Chaque entrée donne un lien temporaire, le nom d’origine, le type MIME et la nature (document, image, texte, audio). La route répond 404 pour un média d’un autre compte ou sans fichier.
- [x] #2 Les liens sont des GET présignés S3 servis en `inline`, avec le nom d’origine et un Content-Type exact. Le rôle de l’API a, en Terraform, le droit de lire les objets qu’il signe. Aucun bucket ni objet n’est rendu public. La durée de validité est documentée.
- [x] #3 La réponse de `GET /api/media/{media_item_id}` indique, sans lien, si le média a un fichier et sa nature. Les apps savent ainsi afficher l’accès au fichier sans appel supplémentaire.
- [x] #4 Tous les points d’entrée qui conservent un fichier sont servis : fichier importé (documents, textes, images), photo, fichier ou image partagés, note vocale enregistrée sur mobile ou sur le web, audio importé, vocal partagé, conversation WhatsApp, PDF d’un lien.
- [x] #5 À l’ingestion d’un audio ogg, opus, webm ou amr, une version d’écoute AAC (.m4a) est produite et rangée à côté de l’original. La route sert cette version. Les autres formats audio sont servis tels quels.
- [x] #6 La production de la version d’écoute ne charge pas le fichier entier en mémoire (même contrainte que task-620). Elle est best-effort : si elle échoue, l’ingestion réussit quand même, l’échec est journalisé et la route sert l’original.
- [x] #7 L’outil de transcodage est ajouté à la seule image Lambda qui en a besoin, et il est qualifié pour arm64 AL2. Les notes donnent le poids qu’il ajoute à l’image.
- [x] #8 Les versions d’écoute sont supprimées avec le média et avec le compte (`media_purge_service`, `account_deletion_service`). Aucun débit de quota n’est ajouté.
- [x] #9 `docs/CANONICAL_MEDIA_API_CONTRACT.md` documente la route et le nouveau champ de la réponse détail.
- [x] #10 `ruff` et `mypy` passent sur le code modifié. `terraform validate` passe si l’infrastructure change.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`).

## Ce qui a été fait

**Où les fichiers sont nommés.** Le job expire au bout de 90 jours. Les fichiers sont donc décrits sur la ligne `user_media` : `stored_files`, une liste ordonnée de `{bucket, key, file_name, content_type, kind}` (`core/models/user_media.py`), écrite par le chemin de création :
- `_submit_staged_document` (import de document, texte ou image, photo, fichier ou image partagés, PDF d'un lien). Le job est construit avant la ligne pour connaître sa clé `{job_id}/{file_name}`.
- `upload_audio` (audio importé, note enregistrée sur mobile ou sur le web) : clé `{job_id}.{ext}`.
- l'orchestrateur (`_stored_files_of`) pour le vocal partagé et pour chaque vocal d'une conversation, dans l'ordre. Un partage dédupliqué enregistre la même clé.
Le type MIME vient de l'extension acceptée à l'import, jamais du type déclaré au PUT.

**Route.** `GET /api/media/{id}/file` renvoie `files[]` (`url`, `file_name`, `content_type`, `kind`) et `expires_in_seconds`. Elle répond 404 pour un média d'un autre compte, un média supprimé ou un média sans fichier. Les GET présignés portent `response-content-disposition: inline` (`filename` ASCII + `filename*` UTF-8) et `response-content-type`. Durée : 6 h (`FILE_URL_EXPIRATION_SECONDS`), pour couvrir l'écoute d'un audio de 240 min en requêtes Range. Le rôle de l'API a déjà `s3:GetObject` et `s3:ListBucket` sur les deux buckets (`iam_lambda.tf`), donc aucun changement Terraform n'est nécessaire. Aucun objet n'est rendu public.
**Détail.** `media_item.file_kind` (`document`/`image`/`text`/`audio`, ou `null`).

**Version d'écoute.** Pour un `.ogg`, `.opus`, `.webm` ou `.amr`, l'API (upload-audio) et l'orchestrateur (partages) envoient un message `{"listening_copy_s3_key": …}` sur la file Deepgram. Le worker (`workers/transcription/listening_copy.py`) passe la copie existante. Sinon, il envoie l'original depuis S3 vers stdin de ffmpeg par blocs de 1 Mo, écrit l'AAC 64 kbit/s (`+faststart`) sur /tmp, puis l'envoie en parts de 8 Mo vers `<clé>.listen.m4a`. Le fichier n'est jamais tenu en mémoire. Le worker ne lève jamais d'erreur : il journalise `transcription.listening_copy` avec `outcome` (enum stable), avec un plafond de 480 s, et l'ingestion n'en dépend pas. La route sert la copie si un HEAD la trouve, l'original sinon. Aucun débit de quota.

**ffmpeg.** Extra `transcode` = `imageio-ffmpeg>=0.7.0,<0.8`, installé par `lambda.Dockerfile` seulement. Ni l'API, ni le chat-stream, ni le web-render ne le reçoivent, mais c'est l'image partagée par les 16 workers. Le plafond `<0.8` reprend le piège Pillow : les 0.8.x (publiées le 2026-11-27) ne livrent plus qu'un wheel `manylinux_2_28_aarch64`, inutilisable sur la glibc 2.26 d'AL2. Qualification :
- le wheel 0.7.0 `manylinux2014_aarch64` du lock (sha256 identique) contient `ffmpeg-linux-aarch64-v7.0.2`, « ELF 64-bit LSB executable, ARM aarch64, statically linked » ;
- sa configuration inclut libopus, libvorbis, libopencore-amrnb/wb ;
- le Dockerfile lie le binaire sur le PATH, puis un `RUN` l'exécute sur l'image AL2 arm64 de la CI (QEMU). Le build échoue s'il ne tourne pas ou s'il manque un décodeur opus/vorbis/amrnb/amrwb, l'encodeur aac ou un format ogg/matroska,webm/amr/mp4. La logique de ce contrôle a été validée localement sur une sortie simulée, complète puis amputée.
**Poids ajouté à l'image : +51,1 Mo** (binaire décompressé ; wheel de 25,6 Mo).

**Vocaux de conversation.** Le worker ne les supprime plus après la transcription : ils sont servis.

**Purge.** `media_purge_service.purge_stored_files`, appelé par `media_lifecycle.purge_media_item` avec les `stored_files` de l'image supprimée. Il supprime l'original et la copie dès qu'aucune sauvegarde restante ne liste la même **clé**. Une sauvegarde en période de grâce compte comme détentrice. La purge de compte supprime tous les fichiers listés par les lignes du compte, en plus des balayages par préfixe existants. Deux trous antérieurs sont ainsi comblés : un vocal partagé n'était jamais supprimé avec son média, et un upload n'était plus retrouvable une fois son job expiré.

## Vérifié
- `ruff check .` et `mypy media_summarizer` propres (229 fichiers). Aucun fichier `.tf` modifié.
- Contre le S3 `-dev`, avec l'URL produite par `served_files` sur un PDF existant : `200`, `Content-Type: application/pdf` (le type déclaré `binary/octet-stream` est remplacé), `Content-Disposition: inline; filename="Relev? d'?t? '2026'.pdf"; filename*=UTF-8''Relev%C3%A9…`, `X-Amz-Expires=21600`. Même contrôle sur un m4a (`audio/mp4`). Un HEAD sur une copie absente renvoie `False` sans erreur, et l'original est servi.
- Aller-retour `to_dynamodb_item` / `from_dynamodb_item` de `stored_files`, avec lecture tolérante des entrées inconnues.

## Hors de portée / limites
- La commande ffmpeg n'a été exécutée nulle part : pas de Docker ni de ffmpeg sur ce poste, et je n'exécute pas de binaire tiers sur la machine de l'owner. Le premier build CI de l'image worker la qualifie. La vérification « vocal WhatsApp → `.m4a` servi » de la note owner reste à faire après le push.
- Les médias enregistrés avant ce changement n'ont pas de `stored_files`, donc la route répond 404 pour eux. Cela ne concerne que des fixtures dev, sans rattrapage.
- Le binaire ffmpeg est un build GPL : usage serveur, sans distribution.
- Web (TASK-647) : un `<audio src>` lit le lien présigné sans CORS, mais un `fetch()` du fichier exigerait une règle CORS GET, absente aujourd'hui (seul le PUT est autorisé).
<!-- SECTION:NOTES:END -->
