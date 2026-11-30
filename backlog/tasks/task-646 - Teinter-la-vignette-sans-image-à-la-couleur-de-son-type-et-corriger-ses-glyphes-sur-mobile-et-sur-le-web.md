---
id: TASK-646
title: >-
  Teinter la vignette sans image à la couleur de son type et corriger ses
  glyphes, sur mobile et sur le web
status: Done
assignee: []
created_date: '2026-11-27 18:59'
updated_date: '2026-11-30 16:44'
labels:
  - mobile
  - web
  - ui
dependencies: []
documentation:
  - mobile-design-mockups/vignette_sans_image/code.html
  - mobile/src/lib/mediaTypeDisplay.ts
  - packages/core/src/media/mediaDisplay.ts
  - mobile/src/constants/theme.ts
priority: medium
type: enhancement
ordinal: 243000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

Quand un média n'a pas d'image, l'app dessine son glyphe de type en contour, couleur `textMuted` (gris-bleu), sur `surfaceContainerLow` (gris chaud). Ce glyphe se lit mal, et toutes ces vignettes se ressemblent.

Deux glyphes sont en plus faux :
- un audio affiche des **notes de musique**, alors qu'il s'agit le plus souvent d'une note vocale ;
- un texte partagé affiche `text-outline`, le « Aa » d'un outil de mise en forme.

TASK-645 donne une couverture dessinée aux audios, aux notes, aux fichiers texte et aux articles sans image. Ce repli reste pourtant affiché dans d'autres cas : un média en cours d'import tant que sa couverture n'est pas arrivée, une image qui ne charge pas, un podcast ou une vidéo sans image, un import échoué, un texte que la police serveur ne sait pas dessiner. Les deux tâches sont indépendantes.

## Décision de l'owner (2026-11-27)

Direction A de `mobile-design-mockups/vignette_sans_image/code.html` (colonne « La couleur du type ») :

- **Fond** : la teinte du badge du type, celle que `getMediaTypeBadgeTones` donne déjà au badge à côté de la vignette.
- **Glyphe** : plein, dans l'encre foncée de la même famille. En mode clair, c'est la teinte que la famille prend dans la palette sombre (par exemple `articleContainer` `#0b4f51` sur `#c1ebec`, `audioContainer` `#275029` sur `#d4e9d2`). En mode sombre, c'est l'inverse : la teinte claire de la famille sur sa teinte sombre.
- **Familles sans teinte propre** (texte, document, lien) : le fond `surfaceContainerHigh` de leur badge et un glyphe `textSubtle`. Le podcast garde le couple de son badge, ambre et `onPrimary`.
- **Glyphes corrigés** : micro pour un audio (`audio`, `audio_file`), journal pour un article, page de texte (`reader`) pour un texte partagé. Les autres types gardent leur sujet actuel (casque, lecture, photos, trombone, lien).

## Faits utiles

Le repli est dessiné à ces endroits :
- **Mobile** :
  - `mobile/src/components/MediaListCard.tsx` (Bibliothèque, recherche, sources d'un dossier) ;
  - `mobile/src/components/HomeTile.tsx` ;
  - `mobile/app/review/index.tsx` ;
  - le bandeau de `mobile/src/components/MediaDetailHero.tsx` ;
  - `mobile/src/components/MediaReaderBar.tsx` ;
  - `mobile/src/components/DigestCoverStack.tsx`.
- **Web** :
  - `web/src/components/Covers.tsx` ;
  - `web/src/components/media/ReadingBody.tsx` ;
  - `web/src/pages/DigestPage.tsx`.

La table « type vers glyphe » existe deux fois :
- `mobile/src/lib/mediaTypeDisplay.ts` (`getMediaTypeIcon`) ;
- `packages/core/src/media/mediaDisplay.ts` (`mediaTypeIconName`), que le web utilise déjà et dont la docstring prévoit que le mobile y passe au prochain changement.

Les icônes du web sont générées depuis la fonte Ionicons (`web/src/components/icons.generated.ts`, `web/scripts/extract_icons.py`). Un glyphe absent de ce jeu retombe silencieusement sur `link-outline`.

## Note à l'owner : à vérifier après le merge et le push sur `main`

Sur TestFlight et sur la web app dev, en mode clair puis en mode sombre :
- Bibliothèque et Accueil avec une note vocale encore en cours d'import ;
- un podcast sans image ;
- un import échoué.

Chaque vignette porte la teinte de son badge et un glyphe lisible.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 À chaque endroit qui dessine le repli, sur mobile et sur le web, le fond est la teinte du badge du type et le glyphe est plein, dans l'encre de la même famille. Plus aucun repli n'est dessiné en textMuted sur surfaceContainerLow.
- [x] #2 Le mode sombre applique la règle inversée (teinte claire de la famille sur sa teinte sombre). Pour chaque couple fond / glyphe, dans les deux thèmes, le contraste calculé est noté en commentaire dans theme.ts et atteint au moins 3:1.
- [x] #3 Un audio (audio, audio_file) affiche un micro, un article un journal, un texte partagé une page de texte (reader), partout où la table des glyphes est lue.
- [x] #4 Il n'existe plus qu'une table « type vers glyphe », celle de packages/core : la copie mobile getMediaTypeIcon est supprimée et ses appelants lisent la table partagée.
- [x] #5 Chaque glyphe de la table existe dans le jeu d'icônes du web : aucun type ne retombe sur link-outline faute d'icône générée.
- [x] #6 La vérification des types TypeScript passe sur mobile/ et sur web/.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`). Direction A de `mobile-design-mockups/vignette_sans_image/`, déjà retenue par l'owner : pas de nouvelle maquette.

## Ce qui a été fait
- **Une seule table de glyphes** : `packages/core/src/media/mediaDisplay.ts`.
  - `mediaTypeIconName` renvoie désormais une union littérale `MediaTypeGlyph`, en glyphes pleins : `headset`, `newspaper` (article), `play-circle`, `images`, `mic` (audio, audio_file), `reader` (shared_text), `document-attach`, `link`.
  - `getMediaTypeIcon` est supprimé du mobile ; tous ses appelants lisent la table partagée.
  - Grâce à l'union, `tsc` prouve que chaque glyphe existe dans `Ionicons.glyphMap` sur mobile et dans `ICON_PATHS` sur le web. Le repli silencieux sur `link-outline` est supprimé des trois sites web.
- **Couleurs**
  - `getMediaTypeFallbackTones` (mobile, `lib/mediaTypeDisplay.ts`) : fond = celui du badge ; glyphe = l'encre de la famille. Les familles teintées prennent leur teinte de l'autre mode (nouveaux jetons `videoGlyph`, `shortVideoGlyph`, `audioGlyph`, `imagePostGlyph`, `articleGlyph`, inversés en sombre). Le podcast prend `onPrimary` sur `primary`. Texte, document et lien prennent `textSubtle` sur `surfaceContainerHigh`.
  - Web : classes `.fb.tone-*` dans `styles.css` (mêmes couples, variante `[data-theme="dark"]`) et helper `fallbackClass` dans `Covers.tsx`.
- **Contrastes** (WCAG, notés dans `theme.ts`), clair / sombre :
  - vidéo 7,24 / 7,24 ;
  - short 7,27 / 7,27 ;
  - audio 7,23 / 7,23 ;
  - photos 7,23 / 7,23 ;
  - article 7,27 / 7,27 ;
  - podcast 11,30 / 9,98 ;
  - neutre 4,56 / 7,85.
  Tous dépassent 3:1. L'ancien gris (`textMuted` sur `surfaceContainerLow`) mesurait 2,61:1 en clair.
- **Replis teintés**
  - Mobile : `MediaListCard`, `HomeTile`, `app/review/index.tsx`, bandeau de `MediaDetailHero`, vignette de `MediaReaderBar` (les deux via une prop `mediaTypeTones` calculée par `CompletedDetailView`), `DigestCoverStack`. S'y ajoute `ArtifactSourcePicker`, qui dessinait aussi un repli sans être listé (composant `SourceFallback`).
  - Web : `MediaCover` (`Covers.tsx`), le héros de `ReadingBody`, les cartes de la pile du Digest (`PileCard`).
  - Le fond teinté ne s'applique que si l'image est absente ou en échec. Le cadre d'une image en chargement reste tonal.
- `web/scripts/extract_icons.py` : ajout de `headset newspaper play-circle images mic reader document-attach link`, retrait de `musical-notes-outline`, `text-outline` et `images-outline`, qui n'étaient plus lus. `icons.generated.ts` a été régénéré avec `uv run --with fonttools`.

## Vérifié
- `npm run typecheck` propre dans `mobile/`, `web/` et `packages/core`.
- `npm run lint` : web propre ; mobile, 0 erreur et 1 avertissement antérieur (`purchaseService.ts:136`). eslint de `packages/core` propre sur le fichier touché.
- `grep` : plus aucun `getMediaTypeIcon`, `musical-notes-outline` ni `"text-outline"` dans les apps.

## Hors de portée
Aucun rendu visuel n'a été vérifié sur appareil ni dans le navigateur dans ce run : pas de navigateur piloté, et l'app ne tourne pas en local. La vérification de la note de la tâche (TestFlight et web dev, clair et sombre) revient à l'owner.
<!-- SECTION:NOTES:END -->
