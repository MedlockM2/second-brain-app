---
id: TASK-647
title: >-
  Ouvrir les fichiers importés et réécouter les audios depuis la page Média, sur
  mobile et sur le web
status: Done
assignee: []
created_date: '2026-11-27 18:57'
updated_date: '2026-11-30 16:55'
labels:
  - mobile
  - web
  - ui
dependencies:
  - TASK-641
documentation:
  - docs/CANONICAL_MEDIA_API_CONTRACT.md
  - mobile/src/components/CompletedDetailView.tsx
  - mobile/src/components/MediaDetailHero.tsx
  - web/src/pages/MediaPage.tsx
  - mobile-design-mockups/my_design_system/DESIGN.md
  - mobile/src/constants/theme.ts
  - web/src/styles.css
  - mobile/src/components/AudioNoteRecorder.tsx
priority: medium
type: feature
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
## Pourquoi

L’owner, le 2026-11-27 : « quand il importe une image il peut la visualiser directement depuis l’app. Pareil pour un fichier pdf, docx etc. […] Pareil pour une note audio il faut pouvoir la réécouter dans l’app. » Aujourd’hui, la page Média d’un import ne montre que le texte extrait. Son titre ne fait rien : il n’ouvre la source que pour un média issu d’une URL (`resolveSourceLink` dans `mobile/src/components/CompletedDetailView.tsx`, `MediaDetailHero`).

TASK-641 fournit la route `GET /api/media/{id}/file`, et un champ de la réponse détail qui dit si le média a un fichier et de quelle nature. Elle produit aussi une version d’écoute AAC pour les audios qu’iOS ne lit pas.

## Décisions de l’owner (2026-11-27, sans benchmark : « restons pragmatiques, je ne veux pas surcompliquer »)

- **Documents, textes et images.**
  - Sur iOS, ils s’ouvrent dans QuickLook, une feuille système qui s’ouvre dans l’app.
  - Sur Android, ils sont confiés à l’app du téléphone qui sait les lire (Photos, lecteur PDF, Word ou Docs). L’owner accepte que l’utilisateur quitte l’app.
  - Il n’y a pas de lecteur maison.
- **Web** : l’owner a laissé ce choix à Claude, qui a retenu la même logique : le lecteur du système, ici celui du navigateur.
  - Images, PDF et textes s’ouvrent dans un nouvel onglet, où le navigateur les affiche.
  - Ce que le navigateur ne sait pas afficher est téléchargé sous son nom d’origine : DOCX, PPTX, XLSX, et HEIC ou TIFF hors Safari.
- **Audio** : un lecteur dans l’app, sur les trois plateformes, réduit à l’essentiel. Il propose lecture et pause, une barre de progression qu’on peut déplacer, et le temps écoulé sur la durée totale. Pour une conversation, il y a un lecteur par vocal, dans l’ordre.
- **Point d’entrée** : on réutilise l’accès existant à la source. Le titre devenu lien, et le contrôle d’ouverture de la source dans l’onglet Lecture, ouvrent le fichier. Quand un média a à la fois une URL d’origine et un fichier, comme le PDF d’un lien (TASK-639), c’est le fichier qui s’ouvre.
- **Hors périmètre** : la synchronisation entre le transcript et l’audio, la vitesse de lecture, la lecture en arrière-plan, les images des posts Instagram ou Facebook, et l’accès au fichier tant que l’envoi n’est pas terminé (task-603).

## Design du lecteur audio (owner, 2026-11-30)

Pas de maquette : « Pas besoin de maquette […] fais en sorte que le lecteur audio respecte le design system et code couleur de deepn ». Le design system est Amber Clarity (`mobile-design-mockups/my_design_system/DESIGN.md`). Ses tokens sont dans `mobile/src/constants/theme.ts` sur mobile et dans `web/src/styles.css` sur le web. Le lecteur est le pendant de l’enregistreur de notes (`mobile/src/components/AudioNoteRecorder.tsx`) et en reprend la grammaire :

- **Bloc** : fond `surfaceContainerLow`, rayon `BorderRadius.lg`, marge intérieure `Spacing.md`. Ni bordure (règle « No-Line » du design system), ni ombre (réservée à la barre du haut et aux conteneurs interactifs principaux).
- **Lecture et pause** : un bouton rond rempli de `primary` (l’ambre), avec un glyphe `onPrimary`, d’au moins `TouchTarget.minimum`. C’est le bouton principal de l’enregistreur, en plus petit. DESIGN.md réserve l’ambre aux actions et aux états actifs : c’est le seul aplat ambre du lecteur.
- **Barre de progression** : piste `surfaceContainerHigh`, partie lue et curseur `primaryInk`. Pas `primary` : l’ambre clair est trop pâle sur le fond pour un trait fin, sous les 3:1 qu’on demande à un graphique. `primaryInk` est l’ambre que l’enregistreur donne déjà à sa forme d’onde. La zone qu’on touche fait au moins `TouchTarget.minimum` de haut, même si la piste est fine.
- **Temps** : `Typography.small` en `textSubtle`, chiffres tabulaires, sens LTR, comme le chronomètre de l’enregistreur.
- **Couleur du type** : le vert `audioContainer` reste celui du badge Audio. Le lecteur ne le reprend pas : son code couleur est celui des actions, l’ambre.
- **Thèmes clair et sombre** : sur mobile, les couleurs passent par `useThemedStyles` ou `useThemeColors` ; sur le web, par les variables CSS. Aucune couleur en dur. Si un token manque, il est ajouté aux deux palettes et à `styles.css`, et son contraste est mesuré dans `mobile/docs/DARK_THEME_CONTRAST.md`.
- **Web** : les contrôles sont dessinés avec ces tokens. Les contrôles natifs de `<audio controls>` ignorent le thème et ne sont pas utilisés.

## Contraintes

- **Module natif.** QuickLook et l’ouverture dans une autre app Android demandent un module natif, ce qui impose un nouveau build : une mise à jour OTA ne suffit pas.
  - Le module doit être maintenu, compatible avec Expo SDK 55 et la New Architecture.
  - Il ne doit pas être réservé aux sponsors : c’est le cas de la doc de `@react-native-documents/viewer`.
  - À défaut, écrire un petit module Expo local.
- **Cache.** QuickLook et Android ont besoin d’une copie locale : le fichier est d’abord téléchargé dans le cache de l’app.
- **Audio sur mobile.** `expo-audio` est déjà une dépendance : le lecteur n’en ajoute pas d’autre.

## Note à l’owner : à vérifier après le merge, le push et un nouveau build

- **Sur iPhone** : ouvrir un PDF, une photo HEIC, un DOCX et un XLSX importés, puis réécouter une note enregistrée, une note enregistrée sur le web (webm) et un vocal WhatsApp.
- **Sur Android** : vérifier que les mêmes fichiers partent vers l’app du téléphone.
- **Sur le web** : vérifier qu’un PDF s’ouvre dans un nouvel onglet et qu’un DOCX se télécharge.
- **Partout** : regarder le lecteur audio en thème clair et en thème sombre.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Sur la page Média d’un média qui a un fichier, le titre et le contrôle d’ouverture de la source ouvrent le fichier. Quand le média a à la fois une URL d’origine et un fichier, c’est le fichier qui s’ouvre. Sans fichier, le comportement actuel reste inchangé.
- [x] #2 Sur iOS, un document, un texte ou une image est téléchargé dans le cache de l’app puis présenté dans QuickLook. Un indicateur reste visible pendant le téléchargement. Fermer QuickLook ramène sur la page Média.
- [x] #3 Sur Android, le fichier téléchargé est confié à l’app du téléphone qui sait l’ouvrir, avec un droit de lecture temporaire. Si aucune app ne peut l’ouvrir, un message le dit.
- [x] #4 Sur le web, images, PDF et textes s’ouvrent dans un nouvel onglet. Les autres formats sont téléchargés sous leur nom d’origine.
- [x] #5 Une note enregistrée, un audio importé et un vocal partagé se lisent dans l’app sur iOS, Android et web, avec lecture et pause, une barre de progression déplaçable, et le temps écoulé sur la durée. Une conversation affiche un lecteur par vocal, dans l’ordre.
- [x] #6 Le lecteur audio applique la section « Design du lecteur audio » de la description, sur mobile et sur le web, en thème clair et en thème sombre. Couleurs, espacements, rayons et tailles viennent des tokens d’Amber Clarity (`mobile/src/constants/theme.ts`, `web/src/styles.css`), sans couleur en dur.
- [x] #7 Un lien expiré est redemandé sans erreur visible pour l’utilisateur. Un fichier indisponible affiche un message qui n’explique aucune cause technique.
- [x] #8 Chaque nouvelle chaîne visible est présente dans les 11 catalogues de `packages/core/src/i18n`, sans clé orpheline ni clé manquante. Les types de la route et du nouveau champ sont dans `packages/core/src/types`.
- [x] #9 `npm run lint` et `npx tsc --noEmit` passent dans `mobile/` et dans `packages/core`. Le typecheck et le build passent dans `web/`.
- [x] #10 Les notes nomment le module natif retenu, confirment qu’un build est nécessaire, et listent les fichiers qui changent le fingerprint Expo.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-30 — Run séquentiel du backlog (`/process-backlog`).

## Module natif retenu
**Un petit module Expo local, `mobile/modules/file-viewer`**, à côté de `google-credential-manager`. Il est autolié comme lui, sans dépendance tierce, et suit la New Architecture puisqu'il est écrit avec l'Expo Modules API de SDK 55.
- iOS (`FileViewerModule.swift`) : `previewAsync(fileUri)` présente un `QLPreviewController` sur le contrôleur le plus haut (`appContext.utilities.currentViewController()`) et ne se résout qu'à la fermeture de la feuille. On revient donc sur la page Média.
- Android (`FileViewerModule.kt`) : `openAsync(contentUri, mimeType)` lance `ACTION_VIEW` avec `FLAG_GRANT_READ_URI_PERMISSION`, un droit de lecture temporaire sur ce seul fichier. Une `ActivityNotFoundException` se résout en `noApp`, avec son propre message.
- `@react-native-documents/viewer` a été écarté, conformément à la tâche (documentation réservée aux sponsors). `react-native-file-viewer` aussi : non maintenu depuis 2021.

**Un nouveau build est nécessaire** : une mise à jour OTA ne suffit pas. Le module est chargé par `requireOptionalNativeModule`, et le runtime `fingerprint` empêche un ancien binaire de recevoir ce code.

**Fichiers qui changent le fingerprint Expo**, vérifiés avec `@expo/fingerprint` (`createFingerprintAsync`, `debug`) :
- `mobile/modules/file-viewer/ios/` : nouvelle source `dir`, raison `expoAutolinkingIos` ;
- `mobile/modules/file-viewer/android/` : nouvelle source `dir`, raison `expoAutolinkingAndroid` ;
- le contenu de `expoAutolinkingConfig:ios` et `:android`, qui liste maintenant `FileViewer`.

`expo-file-system` (`~55.0.22`) passe en dépendance directe de `mobile/package.json` (une ligne de plus dans le lock). La copie hissée 55.0.22 était déjà liée via `expo`, donc aucune nouvelle source native. Une première installation avait créé une copie 55.0.26 imbriquée : elle a été annulée et l'installation refaite avec `--prefer-dedupe`, pour garder une seule copie.

## Ce qui a été fait
- **packages/core**
  - types `MediaFileKind`, `MediaFile`, `MediaFilesResponse` et `MediaItemContract.file_kind` ;
  - `media/playback.ts` (`formatPlaybackClock`, `m:ss` puis `h:mm:ss`) ;
  - 8 clés dans les 11 catalogues (`media.openFileA11y`, `fileOpening`, `fileUnavailable`, `fileNoApp`, `audio.play`, `audio.pause`, `audio.position`, `audio.voiceMessage`). Le nom des vocaux reprend celui de `mediaTitle.label.voiceNote` de chaque langue. Chaque clé est lue, le type `Catalog` garantit qu'aucune ne manque.
- **Mobile**
  - `services/mediaFiles.ts` : la route est rappelée à chaque ouverture, donc le lien est toujours frais ; le fichier est téléchargé dans `Paths.cache/media-files/<id>/<nom d'origine>` (copie réutilisée) ; iOS l'ouvre dans QuickLook, Android dans l'app du téléphone.
  - `CompletedDetailView` : avec un `file_kind`, le titre (bandeau et barre repliée) et le contrôle de la source de l'onglet Lecture ouvrent le fichier, y compris quand le média a aussi une URL. Sans fichier, rien ne change.
  - Une pastille flottante « Ouverture du fichier… » reste affichée pendant le téléchargement. Les messages possibles sont `fileNoApp` et `fileUnavailable`, sans cause technique.
  - `MediaDetailHero` et `MediaReaderBar` reçoivent `linkHint` (la consigne d'accessibilité) au lieu de `sourceHost`.
  - `MediaAudioFiles` : un lecteur par fichier audio, au-dessus du texte dans l'onglet Lecture, avec « Message vocal n » dans une conversation. Il utilise `expo-audio` : lecture/pause, barre déplaçable (zone tactile de 48 pt, sens RTL, actions d'accessibilité ±10 s), temps écoulé sur la durée. Le lien est renouvelé avant expiration et la lecture reprend à la même position.
- **Design du lecteur**, conforme à la description : bloc `surfaceContainerLow` avec rayon `lg` et marge `md`, sans bordure ni ombre ; bouton rond `primary`/`onPrimary` de 48 pt ; piste `surfaceContainerHigh` ; partie lue et curseur `primaryInk` ; horloge `small` `textSubtle` tabulaire en LTR. Tout passe par `useThemedStyles` / `useThemeColors`, aucune couleur en dur. Aucun jeton n'a été ajouté.
- **Web**
  - `media/mediaFiles.ts` : les liens sont chargés avec la page, pour ouvrir l'onglet dans le geste de l'utilisateur, et renouvelés avant expiration. Si le renouvellement est nécessaire, l'onglet est ouvert vide puis pointé vers le fichier.
  - `opensInBrowser` : images, PDF, textes et audio s'ouvrent dans un nouvel onglet. Le reste se télécharge sous son nom d'origine (DOCX, PPTX, XLSX, HEIC/TIFF hors Safari) ; la Content-Disposition du lien porte ce nom.
  - `ReadingBody` : le titre devient un bouton qui ouvre le fichier, et la notice de fin d'article a son bouton (`SourceAccess`). Les messages passent par le toast de `MediaView`.
  - `AudioFiles` : lecteurs dessinés aux variables CSS (`.aplayer*`), sans `<audio controls>`. Une erreur de chargement redemande un lien et reprend la lecture à la même position.

## Vérifié
- `npx tsc --noEmit` et `npm run lint` passent dans `mobile/` (1 avertissement antérieur, `purchaseService.ts:136`) et dans `packages/core`.
- `npm run typecheck`, `npm run lint` et `npm run build` passent dans `web/`.
- Les API natives utilisées existent dans les sources installées d'ExpoModulesCore : `currentViewController()`, `utilities`, `runOnQueue`, `Exceptions.MissingActivity`, `Queues.MAIN`.

## Hors de portée
- Le Swift et le Kotlin n'ont pas été compilés : aucun build natif n'est possible ici (`expo prebuild` et `eas build` sont réservés à l'owner).
- Rien n'a été vu sur appareil ni dans un navigateur : ni QuickLook, ni l'intent Android, ni les lecteurs en clair et en sombre. La note de la tâche (iPhone, Android, web, thèmes) est à faire après le push et un nouveau build.

Owner follow-up :
- `cd mobile && eas build --platform ios --profile internal` (ou le profil habituel), puis la même chose pour Android ;
- dérouler la note de la tâche.
<!-- SECTION:NOTES:END -->
