---
owner_decision: ok   # pending | ok | abandoned | redo | more
---

# Benchmark : importer une vidéo YouTube publique sans sous-titres

## Owner Validation

**Decision**: Accept la recommandation titan + Deepgram (décision de l'owner en conversation, le 2026-12-01). Une vidéo YouTube sans sous-titres passe par `titan_network~titan-youtube-audio`, puis par Deepgram en mode `pull`. Avec modification : `language=multi` s'applique à **tous** les appels Deepgram du projet, et pas seulement à ce chemin, « pour être le plus robuste à tous les cas de figure possibles ».
**Validated at**: 2026-12-01

---

## Recommendation

Quand l'acteur de sous-titres actuel (`starvibe~youtube-video-transcript`) répond « sous-titres désactivés », la chaîne recommandée est la suivante :

1. **Lancer l'acteur Apify `titan_network~titan-youtube-audio`.** Il télécharge l'audio de la vidéo en MP3.
2. **Envoyer le lien du fichier à notre worker Deepgram**, en mode `pull`, avec `language=multi`.

Ce choix repose sur des runs réels faits le 2026-12-01 sur 5 vidéos publiques confirmées « sous-titres désactivés » par notre acteur de production. 8 acteurs Apify y ont été testés.

- **C'est l'acteur audio le plus fiable mesuré : 5 vidéos sur 5**, y compris la conférence de 44 min et le Short. Les autres acteurs audio se font bloquer par YouTube : johnvc 3 sur 5, datapipe 1 sur 5, marielise 0 sur 4, coder2077 0 sur 1.
- **L'audio ne coûte presque rien** : 0,000005 $ par Mo livré, facturé par tranches de 10 Mo, soit 0,0003 $ pour 60 min. Un échec n'est pas facturé. Le coût de l'import est donc celui de Deepgram, qui est déjà notre fournisseur.
- **Un import revient à 0,026 $ pour 5 min et 0,31 $ pour 60 min.** C'est 2,3 fois moins que la première recommandation (codepoetry, transcription par IA : 0,0625 $ et 0,72 $, §4). L'acteur d'IA le moins cher du store, `deapi~youtube-transcript-ai` (0,07 $ pour 60 min), a répondu « transcription service is busy » aux 3 essais.
- **Le coût sort du compte Apify gratuit.** Ce compte est plafonné à 5 $ par mois pour toutes les plateformes réunies (§5). Avec codepoetry, une vidéo de 60 min en aurait pris 14 %. Avec titan, elle en prend 0,006 %, et la transcription est réglée sur le compte Deepgram.
- **Une vidéo sans parole échoue proprement.** Deepgram rend 0 mot, et le worker la classe déjà en `NO_SPEECH_DETECTED`. codepoetry, lui, inventait un texte sur ces vidéos, et le facturait (§3.3). La vidéo de la testeuse est justement une pub sans parole.

Deux réglages sont nécessaires :

1. **`language=multi` pour ce chemin**, à la place de `detect_language`. Sur la conférence chinoise de 5 min, l'orateur glisse quelques phrases en anglais. `detect_language` a choisi l'anglais (confiance 0,38) et n'a rendu que 32 mots. `language=multi` a rendu 909 mots de chinois correct. Ce mode couvre nos 11 langues, ainsi que le grec et le bulgare (§3.1). Il coûte 0,0052 $/min au lieu de 0,0043 $.
2. **Une relance avant d'abandonner.** titan a réussi tous ses runs ici. Mais ses statistiques publiques montrent 15 % de runs en échec sur 30 jours, et l'acteur n'a que 3 mois (§7).

Ce qui reste à surveiller :
- **le prix de titan**, annoncé comme un « tarif de lancement » susceptible de changer ;
- **son stockage** : le fichier est servi par un domaine de Titan Network (pas `api.apify.com`), et le lien dure 24 h. Deepgram le lit dans les secondes qui suivent, et ce sont des contenus publics.

Si titan change de prix ou casse, johnvc est la doublure gratuite (même chaîne Deepgram, 3 vidéos sur 5). codepoetry est le recours fiable mais 2,3 fois plus cher.

## 1. La question et la méthode

La question de la tâche : quel fournisseur obtient de façon fiable, depuis notre backend, l'audio ou une transcription d'une vidéo YouTube publique sans sous-titres ? À quel coût, et comment l'intégrer ?

On ne peut pas y répondre sur papier. YouTube bloque les robots, et les statistiques du store comptent un run comme réussi même quand son seul résultat est une ligne d'erreur. Nos 14 runs d'acteurs audio sans fichier du premier tour sont tous `SUCCEEDED` côté Apify. Tout ce qui suit a donc été mesuré en runs réels.

**Choix de l'owner (2026-12-01) :**
- **Rester sur Apify.** Les deux pistes hors Apify ont été écartées sans être testées : Supadata (TASK-126) demande un compte supplémentaire, et yt-dlp derrière un proxy résidentiel (TASK-145) se heurte aussi au PO Token de YouTube.
- **Après un premier tour** qui recommandait codepoetry à 0,72 $ pour 60 min : « trop cher, cherche moins cher ». Le second tour a passé le store au crible du prix (§1.2).

### 1.1 Les 5 vidéos

Chaque vidéo a d'abord été soumise à **notre acteur de production**, avec l'entrée exacte du worker. Les 5 retenues répondent toutes `status: error`, `error_category: transcripts_disabled`, ce qui donne `NO_TRANSCRIPT_AVAILABLE` chez nous. Un échec chez starvibe n'est pas facturé, donc ce tri ne coûte rien.

| # | Vidéo | Durée | Langue | Parole | Pourquoi elle est là |
| --- | --- | --- | --- | --- | --- |
| v1 | La vidéo de la testeuse du 2026-11-26 (job `dev` en échec, `actor_error_category: transcripts_disabled`), une publicité de marque | 12 s | bulgare (titre) | **non**, musique seule | le cas réel qui a déclenché la tâche |
| v2 | `youtube.com/shorts/oLtNFm9jlOk` | 61 s | bulgare | **non**, chanson | un **Short** vertical (720×1280), adressé par son URL `/shorts/` |
| v3 | `youtube.com/watch?v=_vyMjMj_K8k` | 5 min | chinois, avec quelques phrases en anglais | oui, un monologue | une conférence ordinaire |
| v4 | `youtube.com/watch?v=apkidpdcuMU` | 9 min 20 | chinois | oui, une conférence en public | une conférence ordinaire |
| v5 | `youtube.com/watch?v=BhOqpeOwkkU` | 43 min 43 | grec | oui, une conférence | la vidéo de **plus de 30 minutes** |

Deux constats viennent de ce tri :

- **Les métadonnées de yt-dlp ne suffisent pas pour trier.** Le premier Short retenu (`JaLnRaE3AZ8`) semblait sans sous-titres d'après yt-dlp lancé en local. Starvibe y a pourtant trouvé des sous-titres automatiques en grec, et il a été remplacé.
- **Les vidéos sans sous-titres ne viennent pas seulement de langues rares.** YouTube annonce des sous-titres automatiques en chinois, en grec et en bulgare ([liste officielle](https://support.google.com/youtube/answer/6373554)). Il cite aussi d'autres causes : audio jugé complexe, son médiocre, silence au début, voix qui se chevauchent. La moitié des vidéos retenues ne contiennent **aucune parole**, comme la seule occurrence réelle sur `dev`.

### 1.2 Les candidats

Le store Apify a été parcouru avec 16 requêtes : « youtube mp3 », « youtube audio downloader », « youtube transcript whisper », « speech to text », « transcribe youtube », etc. Cela donne 251 acteurs, et ceux qui récupèrent l'audio ou transcrivent ont été triés par prix. Les tarifs viennent de `GET /v2/acts/{id}`, au palier FREE, celui du compte, lus le 2026-12-01.

**Acteurs qui renvoient un fichier audio** (à transcrire ensuite par Deepgram) :

| Acteur | Prix (palier FREE) | Échec facturé ? | Testé |
| --- | --- | --- | --- |
| `titan_network~titan-youtube-audio` | 0,000005 $/Mo, en tranches de 10 Mo (« tarif de lancement ») | non | ✅ 5 vidéos |
| `johnvc~youtube-download-api` | 0,000011 $/min | non | ✅ 5 vidéos (+3 relances) |
| `datapipe~youtube-video-downloader` | 0,006 $/vidéo, plus l'usage de la plateforme | **oui** | ✅ 5 vidéos |
| `marielise.dev~youtube-video-downloader` | 0,01 $/min en mp3 ; proxy résidentiel optionnel à 0,05 $/Mo | presque rien | ✅ 4 vidéos |
| `coder2077~youtube-video-downloader` | 0,00169 $/fichier | non | ✅ v3 seulement |
| `epctex~youtube-video-downloader` | 0,00015 $ (vidéo 360p) | — | non : il livre de la vidéo, et sa note est de 2,2/5 |
| `myagizm~youtube-mp3-downloader-v2`, `viralanalyzer~…`, `utils~youtube-link` | 0,001 à 0,004 $ | — | non : 2 à 4 utilisateurs, ou tarif de réussite non publié |

**Acteurs qui renvoient un texte** (transcription faite chez eux) :

| Acteur | Prix par minute sans sous-titres | Testé |
| --- | --- | --- |
| `deapi~youtube-transcript-ai` | 0,00106 $ + 0,0075 $/vidéo | ✅ v3 ×3 |
| `x402farm~youtube-transcript-scraper` (Groq Whisper) | 0,004 $ | ✅ v3 |
| `firsthand~…`, `sauliusautomatesit~…`, `topapi~video-transcriber` | 0,005 à 0,0054 $ | non : plus chers que Deepgram (0,0043 $), qu'on a déjà |
| `tubetext~youtube-transcript-fast`, `steadyfetch~media-transcriber` | 0,006 $ | non : idem |
| `codepoetry~youtube-transcript-ai-scraper` | 0,012 $ + 0,0025 $/run | ✅ 5 vidéos |
| `streamers~…`, `memo23~…`, `invideoiq~…` | 0,048 $, 0,048 $, 0,007 $ + 0,045 $/vidéo | non : bien plus chers |

## 2. Résultats des runs

41 runs Apify et 7 appels Deepgram, le 2026-12-01, depuis l'API Apify (les runs s'exécutent chez Apify, pas depuis AWS). La durée est le temps entre le démarrage du run et la lecture du résultat. Le coût est le maximum entre `usageTotalUsd` et les événements facturés valorisés, selon la règle de TASK-633.

### 2.1 Détail par vidéo

| Vidéo | **titan (audio)** | johnvc (audio) | datapipe (audio) | marielise (mp3) | codepoetry (IA) |
| --- | --- | --- | --- | --- | --- |
| v1 testeuse, 12 s | ✅ 65 s · 0,00005 $ | ✅ 44 s · 0,00003 $ | ✅ 33 s · 0,0145 $ | ❌ `LOGIN_REQUIRED` | ✅ 44 s · 0,0145 $ · « \*music\* » |
| v2 Short, 61 s | ✅ 119 s · 0,00005 $ | ✅ 78 s · 0,00003 $ | ❌ bot check · 0,0022 $ | ❌ bot detection | ✅ 17 s · 0,0145 $ · texte inventé |
| v3 zh, 5 min | ✅ 119 s · 0,00005 $ | ❌ `YOUTUBE_BLOCKED` (×2) | ❌ « not available » · 0,0147 $ | ❌ `LOGIN_REQUIRED` | ✅ 28 s · 0,0625 $ |
| v4 zh, 9 min 20 | ✅ 118 s · 0,00005 $ | ✅ 108 s · 0,00013 $ | ❌ bot check · 0,0049 $ | ❌ `LOGIN_REQUIRED` | ✅ 28 s · 0,1225 $ |
| v5 el, 43 min 43 | ✅ 146 s · 0,0002 $ (37 Mo) | ❌ `YOUTUBE_BLOCKED` (×2) | ❌ « not available » · 0,0248 $ | non lancé | ✅ 113 s · 0,5305 $ |

Sur v3 (la vidéo que johnvc n'obtient pas), les autres candidats ont échoué :
- `deapi` : ❌ « transcription service is busy », 3 fois de suite, 11 à 27 s, 0,00005 $ chacun ;
- `x402farm` : ❌ « service résidentiel: http_502 », 22 s, 0 $ ;
- `coder2077` : ❌ `download.failed`, 22 s, 0,00005 $.

### 2.2 Synthèse

| Critère | **titan + Deepgram** | johnvc + Deepgram | codepoetry | datapipe / marielise / coder2077 / deapi / x402farm |
| --- | --- | --- | --- | --- |
| **Réussite au 1er essai** | **5/5** | 3/5 | 5/5 | 1/5 · 0/4 · 0/1 · 0/3 · 0/1 |
| Ce qui est renvoyé | lien vers un MP3 (~0,85 Mo/min) sur le stockage de Titan, valable ~24 h | lien signé vers un m4a dans le key-value store Apify | texte | — |
| Durée d'une réussite | 65–146 s, + 2–6 s de Deepgram | 44–108 s, + 1–2 s | 17–113 s | — |
| Prix par minute | ~0,000005 $ + 0,0052 $ (Deepgram `multi`) | 0,000011 $ + 0,0052 $ | 0,012 $ | — |
| Vidéo sans parole | 0 mot → `NO_SPEECH_DETECTED` | idem | texte inventé, facturé | — |
| Compte qui paie | Deepgram (Apify : négligeable) | Deepgram | Apify (compte gratuit partagé) | — |

## 3. Les points vérifiés

### 3.1 Deepgram lit-il l'audio des acteurs tel quel ? (AC #4)

**Oui, sans le lui envoyer nous-mêmes.** Deepgram récupère lui-même les deux types de liens :
- ceux de titan, servis par le stockage de Titan Network ;
- ceux de johnvc et datapipe : `api.apify.com/v2/key-value-stores/<id>/records/<clé>?signature=…`, qui répond 200 sans jeton, et 403 sans `signature`.

Le CDN de Meta, à l'inverse, refuse que Deepgram récupère ses fichiers. Tous les appels ci-dessous utilisent le mode `pull`, avec les paramètres de `deepgram_worker._build_deepgram_query_params()`.

| Source | Réglage de langue | Durée de l'appel | Résultat |
| --- | --- | --- | --- |
| titan v5 (el, 2 623 s, 37 Mo) | `detect_language` | 6,0 s | `el` détecté, 3 690 mots ; 0,188 $ |
| titan v3 (zh + anglais, 298 s) | `detect_language` | 2,8 s | **`en` détecté (0,38), 32 mots** : seules les phrases anglaises sont transcrites |
| titan v3 | **`language=multi`** | 2,4 s | **909 mots de chinois correct** ; 0,026 $ |
| titan v2 (chanson, 60 s) | `detect_language` | 1,9 s | 0 mot → `NO_SPEECH_DETECTED` (`deepgram_transcript_empty`) |
| johnvc v4 (zh, 559 s) | `detect_language` | 2,2 s | `zh` détecté (0,92), 1 338 mots, même contenu que le texte de codepoetry |
| johnvc v1 · datapipe v1 (pub, 12 s) | `detect_language` | 1,4 · 0,7 s | 0 mot |

**Le réglage de langue compte.** `detect_language` choisit une seule langue pour tout le fichier. Une vidéo qui mêle deux langues peut donc perdre l'essentiel de son contenu. `language=multi` gère ce mélange. Il couvre 55 langues, dont nos 11 (ar, de, en, es, fr, hi, it, ja, nl, pt, zh simplifié), plus le grec et le bulgare. Le mandarin en caractères traditionnels n'en fait pas partie ([models overview](https://developers.deepgram.com/docs/models-languages-overview), [code-switching](https://developers.deepgram.com/docs/multilingual-code-switching)).

Il est facturé 0,0052 $/min au lieu de 0,0043 $ ([pricing](https://deepgram.com/pricing)). Ce constat vaut sans doute aussi pour les autres chemins Deepgram (Instagram, Facebook), mais ce n'est pas l'objet de ce benchmark.

### 3.2 Pourquoi titan plutôt que les autres acteurs audio

- **Les autres échouent parce que YouTube les bloque**, et leurs erreurs le disent : `YOUTUBE_BLOCKED`, la vérification anti-robot de yt-dlp, `LOGIN_REQUIRED`. C'est le même mur que yt-dlp depuis AWS (0 sur 12, TASK-309). johnvc ne réussit qu'une fois sur trois sur les vidéos parlées, et pas mieux au deuxième essai.
- **titan les a toutes obtenues.** Il s'appuie sur l'« infrastructure distribuée » de Titan Network, d'après sa fiche, ce qui explique sans doute qu'il passe. Il est aussi plus lent (65–146 s contre 44–108 s pour johnvc), ce qui est sans importance pour un import en arrière-plan.

### 3.3 Le texte inventé par l'IA sur les vidéos sans parole (codepoetry)

| Vidéo | Caractères | Caractères / minute | Texte |
| --- | --- | --- | --- |
| v1 pub (12 s) | 7 | 35 | `*music*` |
| v2 chanson (61 s) | 34 | 33 | « Субтитры создавал DimaTorzok ПЕСНЯ » (langue détectée : `ru`) |
| v3 zh (5 min) | 1 459 | 293 | vraie transcription |
| v4 zh (9 min 20) | 2 646 | 284 | vraie transcription, fidèle à celle de Deepgram |
| v5 el (43 min 43) | 23 462 | 537 | vraie transcription, avec une incise inventée (« Υπότιτλοι AUTHORWAVE ») |

Whisper invente un texte sur ce qui n'est pas de la parole, et codepoetry facture ces minutes. Ce chemin aurait eu besoin d'un garde-fou heuristique (moins de 40 caractères par minute signifie « pas de parole »). Le chemin Deepgram n'en a pas besoin : Deepgram rend 0 mot sur v1 et v2.

## 4. Coût d'un import complet (AC #5)

Le coût couvre l'obtention de l'audio et la transcription. Il est calculé au barème du budget bêta (`pricing_config_service.provider_tariffs`, tarifs publics au palier FREE ; Deepgram nova-3 à 0,0043 $/min en monolingue, 0,0052 $/min en `multi` ; 1,1188 USD par EUR). L'échec préalable de starvibe est gratuit : mesuré à 0 événement facturé sur les 6 échecs observés. Le MP3 de titan pèse environ 0,85 Mo par minute, soit 1 tranche de 10 Mo pour 5 min et 6 tranches pour 60 min.

| Chemin | Vidéo de 5 min | Vidéo de 60 min |
| --- | --- | --- |
| **titan + Deepgram `multi` (recommandé)** | **0,0261 $ (0,023 €)** | **0,3123 $ (0,279 €)** |
| titan + Deepgram `detect_language` (moins sûr, §3.1) | 0,0216 $ (0,019 €) | 0,2583 $ (0,231 €) |
| johnvc + Deepgram `multi` (doublure) | 0,0261 $ (0,023 €) | 0,3127 $ (0,280 €) |
| codepoetry (premier tour) | 0,0625 $ (0,056 €) | 0,7225 $ (0,646 €) |

Mesuré pour comparaison : les 44 min de v5 ont coûté 0,0002 $ chez titan et 0,188 $ chez Deepgram (`detect_language`).

Ces chiffres ne comptent pas le résumé par le LLM, qui coûte la même chose quel que soit le chemin suivi pour obtenir le texte.

**Ce qui fixe maintenant le prix, c'est Deepgram.** Pour descendre encore, il faudrait un autre fournisseur de transcription : par exemple Whisper chez Groq, l'option dont x402farm se sert. Ce serait un nouveau compte, hors du choix « rester sur Apify ». Son prix n'a pas été vérifié ici. Les acteurs Apify qui revendent une transcription Whisper coûtent tous au moins 0,004 $/min, sauf deapi, qui n'a pas pu répondre.

## 5. Le compte Apify : une contrainte à connaître

Les cinq jetons Apify du secret `media-summarizer-runtime-dev` (`APIFY_YOUTUBE_API_TOKEN`, `_FACEBOOK_`, `_INSTAGRAM_`, `_TIKTOK_`, `_REDDIT_`) mènent **au même compte, sur le plan gratuit**, plafonné à **5 $ par mois** (`GET /v2/users/me/limits` : `maxMonthlyUsageUsd: 5`). Le cycle en cours va du 2026-11-09 au 2026-12-08. Une fois le plafond atteint, tous les imports par Apify échouent jusqu'au cycle suivant, toutes plateformes confondues.

- Avant ce benchmark, le compte avait consommé 3,22 $, dont 3,15 $ les 19 et 20 novembre. Les testeurs ont consommé environ 0,06 $ sur les 7 derniers jours.
- Ce benchmark a coûté 0,90 $ sur Apify, presque tout pour codepoetry au premier tour. Le second tour a coûté 0,001 $. Il reste 0,88 $ jusqu'au 8 décembre.
- Côté Deepgram, il a coûté 0,28 $.

Le chemin recommandé ne pèse presque rien sur ce plafond : la transcription est réglée par le compte Deepgram.

## 6. Quand le nouveau chemin s'applique, et ce que devient un échec (AC #6)

**Il s'applique** seulement quand starvibe renvoie la famille d'erreurs « transcript/caption/subtitle ». C'est la branche de `_classify_actor_error` qui donne aujourd'hui `NO_TRANSCRIPT_AVAILABLE` (`apify_transcripts_disabled`). Une vidéo qui a des sous-titres reste sur starvibe, et ses sous-titres sont gratuits à transcrire. Le nouveau chemin ne s'applique jamais aux vidéos géobloquées, soumises à une limite d'âge, privées ou supprimées.

**Ce que devient un échec**, toujours sous la forme de la carte « Import failed » côté utilisateur, sans raison technique :

| Ce qui arrive | Code de diagnostic | Relance |
| --- | --- | --- |
| titan : ligne en échec ou run en échec | une relance de titan, puis `NO_TRANSCRIPT_AVAILABLE` | une fois |
| Deepgram rend 0 mot | `NO_SPEECH_DETECTED` (déjà fait par le worker Deepgram) | non |
| Deepgram ne peut pas lire le lien (expiré, refusé) | erreur `pull` du worker Deepgram, comme aujourd'hui | selon le worker |
| run Apify en délai dépassé, `apify_payment_required` | même traitement que les erreurs de starvibe aujourd'hui | idem |

Pour la tâche d'implémentation (TASK-643), voici ce qui découle de ce choix, sans en faire une spécification :

- **Un deuxième run démarré depuis le webhook de starvibe**, comme Facebook enchaîne ses acteurs (`apify_orchestration`), avec l'entrée `startUrls: [url]` et `storageType: "apify"`.
- **Sur réussite**, `enqueue_deepgram_transcription(audio_url=downloadedFileUrl, deepgram_mode="pull")`.
- **Un réglage de langue par message** pour passer `language=multi` sur ce chemin. Aujourd'hui, les paramètres Deepgram sont globaux au worker.
- **Les entrées de barème** : titan à 0,00005 $ par tranche de 10 Mo, et Deepgram `multi` à 0,0052 $/min. La réservation peut partir de `duration_seconds`, que donne l'élément d'erreur de starvibe.
- **La ligne « no fallback chain » à corriger** dans `docs/INGESTION_WORKERS_PROVIDERS.md`.

## 7. Risque de maintenance des acteurs

Le store compte un run comme réussi même quand il n'a renvoyé qu'une ligne d'erreur (§1). Ses taux d'échec surestiment donc la fiabilité réelle.

| Acteur | Créé / mis à jour | Utilisateurs (30 j) | Runs (30 j) | Runs `FAILED` (30 j) |
| --- | --- | --- | --- | --- |
| **titan_network~titan-youtube-audio** | 2026-08-27 / 2026-10-27 | 47 | 35 973 | 5 258 (15 %), + 488 en délai dépassé |
| johnvc~youtube-download-api | — / 2026-11-29 | 206 | 147 280 | 0 (mais 9 384 interrompus) |
| codepoetry~youtube-transcript-ai-scraper | — / 2026-12-01 | 656 | 30 166 | 291 (1 %) |
| datapipe~youtube-video-downloader | — / 2026-05-19 | 121 | 619 | 1 |
| marielise.dev~youtube-video-downloader | — / 2026-10-07 | 662 | 137 669 | 4 |
| starvibe~youtube-video-transcript (production) | — / 2026-03-28 | 2 773 | 345 250 | 8 |

Les risques propres à titan :
- **Le prix** est annoncé comme un « tarif de lancement », qu'on doit revérifier sur l'onglet Pricing. Même multiplié par 100, l'audio coûterait 0,03 $ pour 60 min, toujours en dessous de Deepgram.
- **Le fichier transite par un tiers.** Il est servi depuis le stockage de Titan Network, et non depuis le key-value store Apify. Ce sont des vidéos publiques, et le lien expire au bout de ~24 h.
- **L'acteur est jeune** (3 mois). Son taux de runs `FAILED` est le plus élevé du tableau, d'où la relance recommandée.

En cas de panne durable, johnvc se branche à la même place (même chaîne Deepgram, aussi gratuit), au prix d'un taux de succès plus bas. Le dialecte par acteur du worker et `apify_actor_unsupported` rendent un tel changement visible.

## 8. Ce qui n'a pas été mesuré

- **titan sur un plus grand échantillon.** 5 réussites sur 5 est un ordre de grandeur, pas une statistique.
- **deapi et x402farm à un autre moment.** Leurs échecs étaient côté service (« busy », 502), pas des blocages de YouTube.
- **`language=multi` hors de v3** : il n'a été appelé que sur v3.
- **Un fournisseur de transcription autre que Deepgram** (Groq Whisper, etc.).
- **La qualité des transcriptions au-delà d'une lecture** : v3 en `multi` et v4 concordent avec la transcription de codepoetry, et v5 est en grec cohérent.

## Sources

- Fiches et tarifs des acteurs, lus via l'API Apify (`GET /v2/store`, `/v2/acts/{id}`, `/builds/default`) le 2026-12-01 :
  - <https://apify.com/titan_network/titan-youtube-audio>
  - <https://apify.com/johnvc/youtube-download-api>
  - <https://apify.com/codepoetry/youtube-transcript-ai-scraper>
  - <https://apify.com/datapipe/youtube-video-downloader>
  - <https://apify.com/marielise.dev/youtube-video-downloader>
  - <https://apify.com/coder2077/youtube-video-downloader>
  - <https://apify.com/deapi/youtube-transcript-ai>
  - <https://apify.com/x402farm/youtube-transcript-scraper>
  - <https://apify.com/starvibe/youtube-video-transcript>
- Limites et consommation du compte : <https://docs.apify.com/api/v2/users-me-limits-get>
- YouTube, langues et causes d'absence des sous-titres automatiques : <https://support.google.com/youtube/answer/6373554>
- Deepgram :
  - détection de langue : <https://developers.deepgram.com/docs/language-detection>
  - langues de nova-3 et de `multi` : <https://developers.deepgram.com/docs/models-languages-overview>
  - code-switching : <https://developers.deepgram.com/docs/multilingual-code-switching>
  - tarifs : <https://deepgram.com/pricing>
- Internes :
  - benchmark YouTube d'origine : `docs/research/task-126-youtube-extraction/README.md`
  - fin de yt-dlp, 0 sur 12 : TASK-309
  - chaînage des acteurs Facebook : TASK-636, `media_summarizer/workers/facebook_ingestion_worker.py`
  - classification des erreurs d'acteur : `media_summarizer/workers/youtube_ingestion_worker.py`
  - `NO_SPEECH_DETECTED` et paramètres Deepgram : `media_summarizer/workers/transcription/deepgram_worker.py`
  - barème : `media_summarizer/core/services/pricing_config_service.py`
  - coût d'un run Apify : TASK-633
