---
id: TASK-647
title: >-
  Ouvrir les fichiers importés et réécouter les audios depuis la page Média, sur
  mobile et sur le web
status: To Do
assignee: []
created_date: '2026-11-27 18:57'
updated_date: '2026-11-30 15:55'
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
- [ ] #1 Sur la page Média d’un média qui a un fichier, le titre et le contrôle d’ouverture de la source ouvrent le fichier. Quand le média a à la fois une URL d’origine et un fichier, c’est le fichier qui s’ouvre. Sans fichier, le comportement actuel reste inchangé.
- [ ] #2 Sur iOS, un document, un texte ou une image est téléchargé dans le cache de l’app puis présenté dans QuickLook. Un indicateur reste visible pendant le téléchargement. Fermer QuickLook ramène sur la page Média.
- [ ] #3 Sur Android, le fichier téléchargé est confié à l’app du téléphone qui sait l’ouvrir, avec un droit de lecture temporaire. Si aucune app ne peut l’ouvrir, un message le dit.
- [ ] #4 Sur le web, images, PDF et textes s’ouvrent dans un nouvel onglet. Les autres formats sont téléchargés sous leur nom d’origine.
- [ ] #5 Une note enregistrée, un audio importé et un vocal partagé se lisent dans l’app sur iOS, Android et web, avec lecture et pause, une barre de progression déplaçable, et le temps écoulé sur la durée. Une conversation affiche un lecteur par vocal, dans l’ordre.
- [ ] #6 Le lecteur audio applique la section « Design du lecteur audio » de la description, sur mobile et sur le web, en thème clair et en thème sombre. Couleurs, espacements, rayons et tailles viennent des tokens d’Amber Clarity (`mobile/src/constants/theme.ts`, `web/src/styles.css`), sans couleur en dur.
- [ ] #7 Un lien expiré est redemandé sans erreur visible pour l’utilisateur. Un fichier indisponible affiche un message qui n’explique aucune cause technique.
- [ ] #8 Chaque nouvelle chaîne visible est présente dans les 11 catalogues de `packages/core/src/i18n`, sans clé orpheline ni clé manquante. Les types de la route et du nouveau champ sont dans `packages/core/src/types`.
- [ ] #9 `npm run lint` et `npx tsc --noEmit` passent dans `mobile/` et dans `packages/core`. Le typecheck et le build passent dans `web/`.
- [ ] #10 Les notes nomment le module natif retenu, confirment qu’un build est nécessaire, et listent les fichiers qui changent le fingerprint Expo.
<!-- AC:END -->
