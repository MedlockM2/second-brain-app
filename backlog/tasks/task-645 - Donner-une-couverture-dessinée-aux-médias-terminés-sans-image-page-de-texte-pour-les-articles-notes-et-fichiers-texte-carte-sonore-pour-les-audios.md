---
id: TASK-645
title: >-
  Donner une couverture dessinée aux médias terminés sans image : page de texte
  pour les articles, notes et fichiers texte, carte sonore pour les audios
status: Done
assignee: []
created_date: '2026-11-27 18:58'
updated_date: '2026-11-30 16:38'
labels:
  - ingestion
  - backend
  - ui
dependencies:
  - TASK-644
documentation:
  - media_summarizer/core/services/cover_capture.py
  - media_summarizer/core/services/sheet_preview.py
  - media_summarizer/workers/events/media_completed_worker.py
  - docs/research/task-343-document-page-render/README.md
  - mobile-design-mockups/vignette_sans_image/code.html
modified_files:
  - media_summarizer/core/services/drawn_covers.py
  - media_summarizer/core/services/cover_capture.py
  - media_summarizer/workers/events/media_completed_worker.py
  - media_summarizer/utils/database_async.py
  - media_summarizer/utils/s3.py
priority: medium
type: feature
ordinal: 242000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

Un média sans image s'affiche partout avec son glyphe de type gris sur un fond gris. Toutes ces lignes se ressemblent et ne disent rien de leur contenu.

Sur -dev le 2026-11-27, parmi les 232 médias non supprimés, sont concernés : **tous les audios** (10 sur 10 : notes vocales enregistrées dans l'app, fichiers importés, vocaux WhatsApp), **toutes les notes partagées** (4 sur 4) et **un tiers des articles** (24 sur 72).

L'owner a retenu la direction « le contenu comme image » : la vignette montre la matière du média. Le fichier `mobile-design-mockups/vignette_sans_image/code.html` le montre en colonne D.

## Décisions de l'owner (2026-11-27)

- **Même mécanisme que les documents.** Pour un PDF, un DOCX ou un PPTX, la couverture est une image de la page 1. Pour un XLSX, c'est une image dessinée par le serveur (`sheet_preview.py`). Dans les deux cas, elle est cadrée et stockée par `cover_capture.capture_document_page` (task-343 et task-344). Ici on fait de même : le serveur dessine une image et la stocke comme couverture du média. Les apps n'ont rien à changer, et chaque écran qui affiche une couverture en profite, sur mobile comme sur le web.
- **Pour un article, pas de capture de la vraie page web.** Le rendu Chromium ne traite que certaines pages, il ne charge ni images ni polices (`_SKIPPED_RESOURCES`), et depuis eu-west-3 un site de presse afficherait sa demande de consentement aux cookies. On dessine plutôt une page à partir de ce qu'on a déjà : le site, le titre et le texte extrait.
- **La forme d'onde est décorative**, pas mesurée sur le fichier (« pas besoin » de la vraie). Ses barres viennent d'un tirage initialisé par l'identifiant du média : un même média a toujours la même carte. **La durée, elle, est la vraie** : celle que Deepgram a mesurée et que la page du média expose déjà (`transcript.duration_seconds`).
- **Pas de nouvelle maquette** : l'owner l'a écartée. L'aspect attendu est décrit ci-dessous. La colonne D de la maquette montre la carte sonore et la page de note ; pour l'article, elle montre une capture d'écran, qui n'est pas retenue.

## Aspect attendu

Les couleurs viennent de `mobile/src/constants/theme.ts`, figées dans l'image.

- **Page d'article** : papier blanc et marges larges. En tête, le nom du site en petites capitales grises, puis un filet fin, puis le titre en gras sur trois lignes au plus. Viennent ensuite les premières lignes du texte extrait, en gris, jusqu'au bas de l'image. Points de suspension en fin de coupe.
- **Page de note ou de fichier texte** : les premières lignes du texte, à l'encre `#2b2d42`, sur un papier crème (`#fff8d9`), sans titre, pour qu'on la distingue d'un article.
- **Carte sonore** : fond `#d4e9d2` (le `audioContainer` clair). Environ 26 barres verticales en `#275029` (le `audioContainer` sombre), plus hautes au centre qu'aux bords. La durée est écrite en `m:ss`, en gras, en bas à droite. Sans durée connue, seules les barres sont dessinées.
- Le texte utilise la police embarquée par TASK-644. Si un texte contient un caractère qu'elle ne couvre pas, on ne dessine rien et la vignette garde son glyphe.

## Faits utiles

- `media_summarizer/workers/events/media_completed_worker.py` reçoit la fin de chaque import, réussi ou non. Sa docstring le décrit comme l'endroit où tous les chemins d'ingestion aboutissent.
- Une note partagée se termine dans l'orchestrateur d'ingestion (`core/media_ingestion/adapters/orchestrators.py`), sans passer par un worker de traitement. Or Pillow n'est installé que dans l'image worker.
- Un fichier txt, text, md, markdown ou rtf importé est un `document` sans couverture : seuls PDF, DOCX, PPTX et XLSX ont une image de page (`_render_document_page`).
- Rien n'a été déployé, donc rien n'est à rattraper : les médias déjà enregistrés en -dev gardent leur glyphe jusqu'à un nouvel import.

## Note à l'owner : à vérifier après le merge et le push sur `main`

Sur -dev, puis sur TestFlight et sur la web app dev :
- enregistrer une note vocale, partager une note texte, importer un fichier .md ;
- enregistrer un article dont la page n'a pas d'image de partage ;
- vérifier la carte sonore et sa durée, les deux pages de texte, et que l'article sans image a sa page dessinée ;
- vérifier qu'un média qui avait une image l'a gardée.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Un article (type article, quelle que soit sa plateforme) importé avec succès et sans image reçoit une couverture « page d'article » (site, titre, premières lignes du texte extrait), stockée par le même chemin que les couvertures de documents (cover_capture, 640×360) et visible sur les lignes de bibliothèque de ce média.
- [x] #2 Une note partagée (shared_text) et un fichier txt, text, md, markdown ou rtf importés avec succès reçoivent une couverture « page de note » : leurs premières lignes sur papier crème, sans titre.
- [x] #3 Un audio (audio ou audio_file) importé avec succès reçoit la carte sonore. Ses barres sont identiques à chaque dessin du même média, et sa durée réelle est écrite en m:ss quand elle est connue (barres seules sinon).
- [x] #4 Un média qui a déjà une image ne la voit jamais remplacée. Un import en échec ne reçoit pas de couverture dessinée. Les podcasts et les vidéos sans image ne sont pas concernés.
- [x] #5 Un échec du dessin ou du stockage, ou un texte que la police ne couvre pas, laisse le média sans couverture (glyphe) sans faire échouer l'import ni déclencher un nouvel essai SQS. Un événement de fin reçu deux fois ne produit pas deux couvertures différentes.
- [x] #6 Aucun fichier sous mobile/ ni web/ n'est modifié : les apps affichent ces couvertures comme n'importe quelle autre.
- [x] #7 La docstring de cover_capture.py ne présente plus la page de document comme la seule image cadrée et produite par le serveur : elle cite les couvertures dessinées et leur règle.
- [x] #8 ruff et mypy passent sans erreur sur les fichiers modifiés.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`).

## Ce qui a été fait
- `core/services/drawn_covers.py` produit trois dessins de 1280×720 avec la police de TASK-644, cadrés et stockés par `cover_capture.capture_document_page` en 640×360, sous `covers/{media_item_id}.jpg` :
  - **page d'article** (`media_type` `article`) : papier blanc ; nom du site en capitales grises espacées (`creator_name` résolu par l'extracteur, sinon l'hôte) ; filet `outlineVariant` ; titre en gras sur 3 lignes au plus ; texte extrait en `textSubtle` jusqu'au bas de l'image, avec ellipse. Le paragraphe qui répète le titre est retiré, et la page commence au premier vrai paragraphe (au moins 80 caractères parmi les 8 premiers), ce qui écarte les fragments du type « Entités précédentes : ».
  - **page de note** (`shared_text`, et un `document` dont le fichier listé sur la ligne est de nature `text` d'après les `stored_files` de TASK-641) : les lignes telles qu'écrites, encre `#2b2d42` sur crème `#fff8d9`, sans titre. Les lignes vides deviennent un espace, et les marques Markdown sont retirées.
  - **carte sonore** (`audio`, `audio_file`) : 26 barres arrondies `#275029` sur `#d4e9d2`, plus hautes au centre. Leur tirage est initialisé par le SHA-256 du `media_item_id`, donc identique à chaque dessin. La durée réelle s'écrit en `m:ss` en bas à droite, d'après `media_duration_seconds(job)` (celle de Deepgram) ou `duration_seconds` de la ligne ; sans durée, seules les barres sont dessinées.
- Branché dans `media_completed_worker`, branche succès seulement, après l'indexation et avant la notification « prêt ». Ce consommateur tourne dans l'image worker, qui a Pillow, et c'est là qu'aboutit aussi la note partagée terminée dans l'orchestrateur de l'API.
- Règles :
  - rien n'est dessiné si le job a déjà `media_image` ou si une sauvegarde a `thumbnail_url` ;
  - l'image du job est posée par `database_async.set_processing_job_media_image_if_absent`, mise à jour ciblée sous la condition `attribute_not_exists(media_image)`. Une image existante n'est donc jamais remplacée, aucune écriture concurrente n'est écrasée, et un événement rejoué ne fait rien. Ensuite `thumbnail_url` est recopié vers chaque sauvegarde sans image (`mirror_attributes`) ; les sauvegardes dédupliquées suivantes l'héritent du job ;
  - tout texte dessiné passe par `drawing_font.covers` : un caractère non couvert (CJK, emoji 🎤 d'une conversation…) annule le dessin ;
  - toute erreur est journalisée (`media_cover.drawing_failed` / `drawing_skipped`) et ne remonte jamais.
- `s3.read_object_prefix` : le texte est lu par un GET Range de 8 Kio au plus, jamais le transcript entier.
- `cover_capture` : la docstring cite les deux familles d'images produites par le serveur (page de document, couverture dessinée) et leur règle. `capture_document_page` accepte `source`, journalisé.
- Aucun fichier sous `mobile/` ni `web/` n'est touché.

## Vérifié
- `ruff check .` et `mypy media_summarizer` propres (231 fichiers).
- Rendus réels en local, regardés en 640×360 et à la taille d'une tuile (112×63) :
  - page d'article sur le vrai texte -dev de « Commune de Paris » (lu via `read_object_prefix`) ;
  - article à titre long, tronqué à 3 lignes ;
  - note avec liste et ligne vide, note `.md` sans ses marques ;
  - carte sonore avec « 3:07 » et « 62:03 », et sans durée.
- Deux dessins de la même graine donnent des PNG identiques octet pour octet. Une note japonaise et une note avec 🎤 renvoient `None`.
- `set_processing_job_media_image_if_absent` contre `processing_jobs-dev` sur un id inexistant : expression acceptée, `False`, aucun item créé.

## Pour l'owner, après le push
La vérification de la note de la tâche reste à faire (note vocale, note texte, `.md`, article sans image, média avec image inchangé). Seuls les médias enregistrés après TASK-641 ont des `stored_files`, donc seul un `.txt`/`.md`/`.rtf` importé après ce déploiement reçoit la page de note.
<!-- SECTION:NOTES:END -->
