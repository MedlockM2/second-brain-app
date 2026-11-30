---
id: TASK-644
title: >-
  Embarquer une police pour les images que dessine le serveur, et ne plus
  afficher de carrés à la place des accents dans l'aperçu XLSX
status: Done
assignee: []
created_date: '2026-11-27 18:58'
updated_date: '2026-11-30 16:31'
labels:
  - ingestion
  - backend
  - bug
dependencies: []
documentation:
  - media_summarizer/core/services/sheet_preview.py
  - docs/research/task-343-document-page-render/README.md
modified_files:
  - media_summarizer/assets/fonts/NotoSans-Regular.ttf
  - media_summarizer/assets/fonts/NotoSans-Bold.ttf
  - media_summarizer/assets/fonts/OFL.txt
  - media_summarizer/core/services/drawing_font.py
  - media_summarizer/core/services/sheet_preview.py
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
- [x] #1 Les fichiers Noto Sans Regular et Bold (TTF statiques) et leur licence OFL.txt sont versionnés dans un seul dossier du package media_summarizer, donc embarqués dans l'image worker par le COPY existant ; aucun Dockerfile n'est modifié pour cela.
- [x] #2 Un seul module fournit cette police à tout dessin fait par le serveur. sheet_preview.py l'utilise, et plus aucun appel à ImageFont.load_default ne subsiste dans media_summarizer/ (vérifiable par grep).
- [x] #3 Ce module permet de savoir si la police couvre un texte donné. L'aperçu XLSX renonce à se dessiner (la vignette garde son glyphe) quand un texte qu'il afficherait contient un caractère non couvert, au lieu de dessiner un carré.
- [x] #4 La docstring de sheet_preview.py ne dit plus qu'aucune police n'est nécessaire, et nomme la police embarquée ainsi que la règle « pas de dessin plutôt qu'un carré ».
- [x] #5 ruff et mypy passent sans erreur sur les fichiers modifiés.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`).

## Ce qui a été fait
- `media_summarizer/assets/fonts/` contient `NotoSans-Regular.ttf` (431 364 o), `NotoSans-Bold.ttf` (432 376 o) et `OFL.txt` (SIL OFL 1.1, « Copyright 2022 The Noto Project Authors »), soit environ 0,86 Mo. Ce sont les TTF statiques non hintés du dépôt officiel `notofonts/notofonts.github.io` (`fonts/NotoSans/unhinted/ttf/`), et la licence vient de `notofonts/latin-greek-cyrillic`. Le `COPY media_summarizer/` existant les met dans l'image worker : aucun Dockerfile n'est touché.
- Un seul module, `core/services/drawing_font.py` :
  - `font(size, bold=False)` renvoie un `FreeTypeFont` mis en cache, avec import paresseux de Pillow ;
  - `covers(text, bold=False)` dit si chaque caractère a un glyphe. Pillow n'exposant pas la couverture, le module lit la table `cmap` du TTF (sous-tables Unicode format 4 et 12, glyphe ≠ 0) : 2 965 points de code pour chaque graisse.
- `sheet_preview.py` utilise Noto Sans Bold pour la ligne d'en-tête et Regular pour le reste. Il calcule d'abord tous les libellés affichés (après troncature) et renvoie `None` si l'un d'eux contient un caractère non couvert : la vignette garde son glyphe. La docstring nomme la police et la règle « pas de dessin plutôt qu'un carré ».
- `grep -rn load_default media_summarizer/` ne renvoie plus rien.

## Vérifié
- `ruff check .` et `mypy media_summarizer` sont propres (230 fichiers).
- Rendu réel en local avec Pillow 11 : un tableur « Produit / Catégorie / Prix / Été 2026 » avec « Café crème », « 12 € », « Crêpe… », « Ñandú », « ß » et « Bánh mì Việt » s'affiche correctement, en-tête en gras, sans aucun carré.
- Un tableur japonais renvoie `None`, de même qu'un tableur latin avec une cellule « 東京 » visible.
- `covers` renvoie True pour é è à ç — € ñ ü ß ệ Ω Ж, et False pour 日 et ع.

## Pour l'owner, après le push
La vérification de la note de la tâche reste à faire sur -dev : un XLSX accentué affiche ses accents, un XLSX japonais garde son glyphe. Les aperçus déjà stockés ne sont pas régénérés.
<!-- SECTION:NOTES:END -->
