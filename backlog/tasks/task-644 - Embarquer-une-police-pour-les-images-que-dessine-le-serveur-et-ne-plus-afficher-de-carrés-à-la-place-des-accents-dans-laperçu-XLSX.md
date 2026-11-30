---
id: TASK-644
title: >-
  Embarquer une police pour les images que dessine le serveur, et ne plus
  afficher de carrés à la place des accents dans l'aperçu XLSX
status: To Do
assignee: []
created_date: '2026-11-27 18:58'
labels:
  - ingestion
  - backend
  - bug
dependencies: []
documentation:
  - media_summarizer/core/services/sheet_preview.py
  - docs/research/task-343-document-page-render/README.md
priority: medium
type: bug
ordinal: 241000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

La couverture d'un tableur importé (XLSX) est dessinée par le serveur avec Pillow (`media_summarizer/core/services/sheet_preview.py`, task-344). Faute de police installée dans l'image Lambda, le module utilise la police intégrée à Pillow, `ImageFont.load_default(size=...)`. Cette police (Aileron) **n'a aucun caractère accentué**.

Constaté le 2026-11-27 avec Pillow 11.3 : é, è, à, ç, —, €, ñ, ü, ß, ainsi que le chinois, l'arabe et le devanagari, sortent tous comme le glyphe « caractère manquant », c'est-à-dire un carré. Un tableur français avec « Café » ou « Été » affiche donc « Caf▯ » sur sa couverture. Le même défaut a été vu en prototypant une page d'article : « troisième » est devenu « trois▯me ».

La tâche suivante dessine d'autres couvertures côté serveur (page de texte pour les articles, notes et fichiers texte ; carte sonore pour les audios) et a besoin de la même police. Celle-ci passe donc en premier.

## Décision de l'owner (2026-11-27)

« Si une police est nécessaire je te laisse en embarquer une. » Le choix retenu est **Noto Sans** (licence SIL OFL 1.1), Regular et Bold, en TTF statiques. Elle couvre le latin (dont le vietnamien), le grec et le cyrillique, et pèse environ 1 Mo pour une image worker d'environ 390 Mo.

Les écritures qu'elle ne couvre pas (chinois, japonais, arabe, hindi) ne sont pas dessinées. La couverture reste best-effort, comme tout ce que fait `cover_capture` : la vignette garde son glyphe de type. On ne dessine jamais de carré.

## Faits utiles

- `infrastructure/docker/lambda.Dockerfile` copie tout `media_summarizer/` dans l'image (`COPY media_summarizer/ ./media_summarizer/`). Un fichier rangé dans le package est donc présent dans la Lambda sans autre changement.
- Pillow n'est installé que dans l'image worker (extra `worker` de `pyproject.toml`), pas dans l'image API.
- Il n'y a pas de rétro-application : un aperçu XLSX déjà stocké en -dev garde ses carrés jusqu'à un nouvel import.

## Note à l'owner : à vérifier après le merge et le push sur `main`

Sur -dev, importer un XLSX dont les cellules contiennent des accents (par exemple « Café », « Été », « 12 € ») : la couverture les affiche correctement. Importer ensuite un XLSX en japonais : la vignette garde son glyphe, sans carré.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Les fichiers Noto Sans Regular et Bold (TTF statiques) et leur licence OFL.txt sont versionnés dans un seul dossier du package media_summarizer, donc embarqués dans l'image worker par le COPY existant ; aucun Dockerfile n'est modifié pour cela.
- [ ] #2 Un seul module fournit cette police à tout dessin fait par le serveur. sheet_preview.py l'utilise, et plus aucun appel à ImageFont.load_default ne subsiste dans media_summarizer/ (vérifiable par grep).
- [ ] #3 Ce module permet de savoir si la police couvre un texte donné. L'aperçu XLSX renonce à se dessiner (la vignette garde son glyphe) quand un texte qu'il afficherait contient un caractère non couvert, au lieu de dessiner un carré.
- [ ] #4 La docstring de sheet_preview.py ne dit plus qu'aucune police n'est nécessaire, et nomme la police embarquée ainsi que la règle « pas de dessin plutôt qu'un carré ».
- [ ] #5 ruff et mypy passent sans erreur sur les fichiers modifiés.
<!-- AC:END -->
