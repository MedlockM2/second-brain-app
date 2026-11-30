---
id: TASK-641
title: >-
  Servir aux apps le fichier d’un média importé, et une version d’écoute des
  audios qu’iOS ne lit pas
status: To Do
assignee: []
created_date: '2026-11-27 17:43'
updated_date: '2026-11-27 18:57'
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
- [ ] #1 `GET /api/media/{media_item_id}/file` renvoie la liste des fichiers d’un média de l’appelant : un seul pour un import, un par vocal et dans l’ordre pour une conversation. Chaque entrée donne un lien temporaire, le nom d’origine, le type MIME et la nature (document, image, texte, audio). La route répond 404 pour un média d’un autre compte ou sans fichier.
- [ ] #2 Les liens sont des GET présignés S3 servis en `inline`, avec le nom d’origine et un Content-Type exact. Le rôle de l’API a, en Terraform, le droit de lire les objets qu’il signe. Aucun bucket ni objet n’est rendu public. La durée de validité est documentée.
- [ ] #3 La réponse de `GET /api/media/{media_item_id}` indique, sans lien, si le média a un fichier et sa nature. Les apps savent ainsi afficher l’accès au fichier sans appel supplémentaire.
- [ ] #4 Tous les points d’entrée qui conservent un fichier sont servis : fichier importé (documents, textes, images), photo, fichier ou image partagés, note vocale enregistrée sur mobile ou sur le web, audio importé, vocal partagé, conversation WhatsApp, PDF d’un lien.
- [ ] #5 À l’ingestion d’un audio ogg, opus, webm ou amr, une version d’écoute AAC (.m4a) est produite et rangée à côté de l’original. La route sert cette version. Les autres formats audio sont servis tels quels.
- [ ] #6 La production de la version d’écoute ne charge pas le fichier entier en mémoire (même contrainte que task-620). Elle est best-effort : si elle échoue, l’ingestion réussit quand même, l’échec est journalisé et la route sert l’original.
- [ ] #7 L’outil de transcodage est ajouté à la seule image Lambda qui en a besoin, et il est qualifié pour arm64 AL2. Les notes donnent le poids qu’il ajoute à l’image.
- [ ] #8 Les versions d’écoute sont supprimées avec le média et avec le compte (`media_purge_service`, `account_deletion_service`). Aucun débit de quota n’est ajouté.
- [ ] #9 `docs/CANONICAL_MEDIA_API_CONTRACT.md` documente la route et le nouveau champ de la réponse détail.
- [ ] #10 `ruff` et `mypy` passent sur le code modifié. `terraform validate` passe si l’infrastructure change.
<!-- AC:END -->
