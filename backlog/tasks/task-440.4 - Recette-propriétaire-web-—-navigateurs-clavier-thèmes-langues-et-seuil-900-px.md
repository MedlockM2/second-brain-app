---
id: TASK-440.4
title: 'Recette agent web — navigateurs, clavier, thèmes, langues et seuil 900 px'
status: To Do
assignee:
  - agent
created_date: '2026-11-04 19:12'
updated_date: '2026-11-19 10:58'
labels:
  - web
  - v1-launch
  - release
  - agent
  - recette
dependencies:
  - TASK-591
  - TASK-601
references:
  - mobile-design-mockups/web_app_owner_direction/README.md
  - web/src/App.tsx
  - web/src/components/Dialog.tsx
  - web/src/styles.css
  - TASK-601
parent_task_id: TASK-440
priority: medium
type: task
ordinal: 198000
dispatchable: true
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Responsabilité : agent de recette — exécuter lui-même les parcours avec les outils autorisés de contrôle navigateur/ordinateur, recueillir les constats et livrer le rapport depuis son worktree. Le propriétaire fournit ponctuellement les accès/consentements qu’il ne peut pas déléguer et conserve les décisions de publication et de go/no-go. La recette est dispatchable ; elle n’est pas réservée au propriétaire.

Méthode de vérification autonome demandée par le propriétaire :
- Vérifier en début de run les outils de navigation disponibles, navigateurs/versions, origine de la web app, environnement AWS dev, comptes de recette dédiés et fixtures utilisables. Employer un profil de recette séparé des comptes personnels. Utiliser les mécanismes d’accès autorisés sans copier de credential dans la tâche ni dans le rapport.
- Piloter le vrai navigateur : ouvrir les écrans, cliquer/saisir, parcourir les états et observer le résultat effectif après chaque action. Le contrôle ordinateur est approprié pour les interfaces d’extension, popup et menu contextuel que l’outil de pages web ne sait pas atteindre. Utiliser uniquement les outils autorisés par l’environnement ; ne pas contourner une désactivation du contrôle navigateur.
- Compléter, quand utile, par les API existantes et les lectures AWS autorisées pour confirmer sauvegarde, destination, résultat ou révocation. Un appel API, une lecture du code, un build vert ou une capture isolée ne remplace pas la vérification des interactions d’interface concernées. Le backend reste celui déployé sur AWS, sans FastAPI in-process, backend local ou API simulée.
- Il s’agit d’une recette exploratoire pilotée par l’agent, sans nouvelle suite de tests automatisés, harness ni scripts de tests persistants au dépôt. La tâche ne demande ni merge/push, ni déploiement de sa branche, ni publication store. Vérifier le système déjà mis à disposition par les dépendances, relever sa révision réellement servie et ne pas attribuer à cette révision une correction seulement présente dans le worktree.
- Si un outil, compte, code de connexion, consentement ou action sensible exige une intervention, demander uniquement ce qui manque puis poursuivre les scénarios indépendants. Ne pas acheter, publier, modifier les protections/quotas globaux, injecter de pannes dans les fournisseurs ni supprimer de données non prévues par la recette. Une permission requise par l’outil reste requise. Les comptes/fixtures sacrifiables et le périmètre des mutations sont explicités avant les actions ; les cas irréversibles non autorisés restent à faire confirmer.
- Produire une matrice scénario / navigateur / résultat observé / preuve / anomalie avec statuts vérifié, échec ou non vérifié. Les preuves sont expurgées de données personnelles, credentials, codes d’appairage, payloads et contenus privés avant tout dépôt. Créer ou réutiliser les tâches de correction après recherche, avec reproduction et gravité. Fournir une conclusion technique et les limites ; le go/no-go appartient au propriétaire. Ne jamais cocher comme validé un parcours non exécuté. Si l’absence d’outil ou de prérequis empêche une vérification demandée, laisser son critère non atteint et expliquer la limite ; ne pas clore sur une simple checklist théorique.

Une compilation réussie ne garantit pas le rendu ni les interactions de la direction desktop de l’owner. Audit du 2026-11-04 : aucune navigation visuelle effectuée, l’accès navigateur étant désactivé dans cette session. Consigner une vraie recette visuelle et interactive sur Chrome, Safari et Firefox ; Edge est aussi contrôlé pour le volet extension. L’agent mène cette recette et ouvre les tâches de correction nécessaires ; le propriétaire tranche ensuite le go/no-go.

Parcours : fenêtre d’ordinateur de 720 à 1 300 px, panneau de l’extension ouvert à côté et zoom — la barre ne perd jamais Ajouter ni Mon compte, la recherche se replie en icône sous 1 060 px, sous 1 100 px un seul volet latéral reste ouvert, sous 720 px la page défile horizontalement ; trois volets et réduction/élargissement ; clavier, tabulation, focus initial/restitution/confinement dans les dialogues, menus et raccourcis sans interférence avec les champs ; clair/sombre et préférences système ; langues longues et arabe RTL ; chargement/vide/erreur/refus ; page d’installation seule sur téléphone (écran tactile sans souris, sous 900 px ; jamais sur ordinateur, quelle que soit la largeur de la fenêtre), liens bêta utilisables et absence de session/API montée dans ce cas. L’owner a exclu la web app mobile en V1 : ne pas transformer cette recette en développement responsive téléphone. Le paquet monolithique d’environ 1,28 Mo est un point de mesure du premier chargement, pas une injonction à changer la stratégie i18n ni à ouvrir un benchmark.

Contraintes : aucun nouveau test automatisé. Ne pas modifier le sync Spotify, la livraison email, la génération des quiz, Whisper ni la facturation à crédits. Aucun secret, identité de compte ou compte reviewer dans les fichiers suivis. Les contrats restent sous /api/media et /api/artifacts.

Livrable : docs/validation/task-440.4-web-interface/README.md. La mise en service TASK-591 est un prérequis externe : la recette contrôle ce qui est déjà servi, elle ne déploie pas le code de son worktree. Les résultats de ce rapport alimentent TASK-440.

Prérequis de capacité : consulter TASK-601 avant exécution et employer la session/runtime équipée qui y est consignée. Un dispatch vers un worker sans contrôle navigateur/ordinateur n’est pas une recette exécutée ; demander le lancement dans l’environnement autorisé approprié, poursuivre les contrôles indépendants possibles et laisser les parcours UI non réalisés explicitement non vérifiés. La désactivation du navigateur lors d’un ancien audit ne prouve pas son état au début de ce run.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 La matrice navigateur/OS, largeur, thème et langues examinés est consignée avec observations, captures anonymisées utiles et limites explicites.
- [ ] #2 Le compte rendu traite navigation clavier, dialogues et focus, disposition des volets aux largeurs de fenêtre d’ordinateur et page d’installation sur téléphone, sans promettre une version téléphone de l’app web.
- [ ] #3 Les anomalies de rendu ou d’accessibilité bloquantes ont leurs tâches de correction ; les lenteurs de premier chargement sont qualifiées et une conclusion technique et ses limites sont transmises à TASK-440.
- [ ] #4 Le rapport décrit le contrôle navigateur/ordinateur effectivement utilisé, le préflight des accès, les versions et la révision réellement servie ; il distingue les constats UI des contrôles API/AWS complémentaires et des simples contrôles statiques.
- [ ] #5 La matrice scénario/navigateur fournit résultats, preuves expurgées, cas non vérifiés et demandes ponctuelles d’intervention ; les anomalies sont reliées à leurs tâches et la conclusion technique ne se substitue pas au go/no-go propriétaire.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
2026-11-19 — Run séquentiel du backlog (`/process-backlog`) : recette non exécutée, la tâche reste en To Do. Aucun parcours n'a été vérifié.

Ce qui bloque : la session n'avait aucun contrôle navigateur capable d'agir. Les outils Claude in Chrome et le navigateur intégré n'étaient pas disponibles, et computer-use n'accorde aux navigateurs que le niveau « read ». Aucun runtime équipé n'est consigné, TASK-601 ayant été close sans sa fiche.

Ce qu'il faut de l'owner : relancer cette tâche dans une session où un navigateur est pilotable. Comme la tâche couvre plusieurs navigateurs, il faut aussi dire lesquels sont installés et accessibles.
<!-- SECTION:NOTES:END -->
