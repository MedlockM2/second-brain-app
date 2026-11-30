---
id: TASK-645
title: >-
  Donner une couverture dessinée aux médias terminés sans image : page de texte
  pour les articles, notes et fichiers texte, carte sonore pour les audios
status: To Do
assignee: []
created_date: '2026-11-27 18:58'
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
- [ ] #1 Un article (type article, quelle que soit sa plateforme) importé avec succès et sans image reçoit une couverture « page d'article » (site, titre, premières lignes du texte extrait), stockée par le même chemin que les couvertures de documents (cover_capture, 640×360) et visible sur les lignes de bibliothèque de ce média.
- [ ] #2 Une note partagée (shared_text) et un fichier txt, text, md, markdown ou rtf importés avec succès reçoivent une couverture « page de note » : leurs premières lignes sur papier crème, sans titre.
- [ ] #3 Un audio (audio ou audio_file) importé avec succès reçoit la carte sonore. Ses barres sont identiques à chaque dessin du même média, et sa durée réelle est écrite en m:ss quand elle est connue (barres seules sinon).
- [ ] #4 Un média qui a déjà une image ne la voit jamais remplacée. Un import en échec ne reçoit pas de couverture dessinée. Les podcasts et les vidéos sans image ne sont pas concernés.
- [ ] #5 Un échec du dessin ou du stockage, ou un texte que la police ne couvre pas, laisse le média sans couverture (glyphe) sans faire échouer l'import ni déclencher un nouvel essai SQS. Un événement de fin reçu deux fois ne produit pas deux couvertures différentes.
- [ ] #6 Aucun fichier sous mobile/ ni web/ n'est modifié : les apps affichent ces couvertures comme n'importe quelle autre.
- [ ] #7 La docstring de cover_capture.py ne présente plus la page de document comme la seule image cadrée et produite par le serveur : elle cite les couvertures dessinées et leur règle.
- [ ] #8 ruff et mypy passent sans erreur sur les fichiers modifiés.
<!-- AC:END -->
