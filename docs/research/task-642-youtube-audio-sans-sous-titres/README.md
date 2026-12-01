---
owner_decision: pending   # pending | ok | abandoned | redo | more
---

# Benchmark : importer une vidéo YouTube publique sans sous-titres

## Owner Validation

**Decision**: _(à remplir par l'owner après relecture — texte libre décrivant la décision finale : accept recommandation X, reject parce que Y, accept with modifications Z, OU, si redo, les consignes précises de correction à intégrer au prochain passage)_
**Validated at**: _(date ISO à remplir par l'owner)_

---

## Recommendation

**Quand l'acteur de sous-titres actuel (`starvibe~youtube-video-transcript`) répond « sous-titres désactivés », relancer la vidéo sur l'acteur Apify `codepoetry~youtube-transcript-ai-scraper` avec `enableAiFallback: true`.** Cet acteur transcrit lui-même l'audio avec Whisper et renvoie un texte. Il n'y a pas de fichier audio à obtenir ni d'appel Deepgram.

Ce choix repose sur des runs réels faits le 2026-12-01 sur 5 vidéos publiques confirmées « sous-titres désactivés » par notre acteur de production :

- **C'est la seule solution qui a tout réussi : 5 vidéos sur 5.** Les trois acteurs qui récupèrent l'audio se font bloquer par YouTube : johnvc 3 sur 5, datapipe 1 sur 5, marielise 0 sur 4. Une deuxième tentative de johnvc n'a rien changé (0 sur 2).
- **Il est rapide :** 17 à 113 s, dont 113 s pour 44 min de vidéo.
- **Il ne facture que les réussites :** 0,0025 $ par run, plus 0,012 $ par minute transcrite, arrondie à la minute supérieure. C'est 2,8 fois le prix de l'audio + Deepgram (0,0043 $/min). Ce surcoût achète la fiabilité, que le chemin audio n'a pas.
- **Il s'intègre comme starvibe :** même compte Apify, même mécanisme de démarrage asynchrone et de webhook (`apify_orchestration`), et un texte qui suit le chemin du texte de starvibe.

Trois conditions vont avec :

1. **Un garde-fou « pas de parole ».** Sur une vidéo sans parole, Whisper invente un texte, et l'acteur le facture. La pub de la testeuse a donné « \*music\* ». Une chanson a donné « Субтитры создавал DimaTorzok », une phrase connue des hallucinations de Whisper. Une transcription de moins de **40 caractères par minute de vidéo** doit échouer en `NO_SPEECH_DETECTED`, le code qu'utilise déjà le worker Deepgram. Les vidéos parlées mesurées produisent 284 à 537 caractères par minute (§3.3).
2. **Une entrée au barème du budget bêta** pour cet acteur, et une réservation calculée sur la durée. L'élément d'erreur de starvibe donne déjà `duration_seconds` : la réservation vaut 0,0025 + 0,012 × ⌈durée en minutes⌉ $.
3. **Une limite de durée à trancher par l'owner.** L'acteur refuse lui-même toute vidéo de plus de 120 min. Une vidéo de 60 min coûte 0,72 $, soit 14 % du plafond mensuel de 5 $ du compte Apify. Ce plafond est partagé par toutes les plateformes, car les cinq jetons Apify mènent au même compte gratuit (§5). Je recommande `skipAiFallbackIfLongerThan: 60` tant que le compte reste gratuit.

Si ce chemin échoue, la vidéo finit comme aujourd'hui : la carte « Import failed », avec un code de diagnostic plus précis (§6).

## 1. La question et la façon d'y répondre

La question de la tâche : quel fournisseur obtient de façon fiable, depuis notre backend, l'audio ou une transcription d'une vidéo YouTube publique sans sous-titres ? À quel coût, et comment l'intégrer ?

On ne peut pas y répondre sur papier. YouTube bloque les robots, et le taux de succès réel d'un acteur ne se lit pas sur sa fiche. Les statistiques du store comptent un run comme réussi même quand son seul résultat est une ligne d'erreur. Nos 14 runs d'acteurs audio sans fichier sont tous `SUCCEEDED` côté Apify. Tout ce qui suit a donc été mesuré en runs réels.

**Choix de l'owner (2026-12-01) : rester sur Apify.** Les deux pistes hors Apify ont été écartées sans être testées :
- Supadata, recommandée par TASK-126, demande un compte supplémentaire.
- yt-dlp derrière un proxy résidentiel (TASK-145, en V2) ne suffit probablement pas : YouTube exige aussi un PO Token, qui ne se génère que dans un navigateur.

Ce sont donc 4 acteurs Apify qui sont comparés, plus l'acteur de production en témoin.

### 1.1 Les 5 vidéos

Chaque vidéo a d'abord été soumise à **notre acteur de production**, avec l'entrée exacte du worker. Les 5 retenues répondent toutes `status: error`, `error_category: transcripts_disabled`, ce qui donne `NO_TRANSCRIPT_AVAILABLE` chez nous.

| # | Vidéo | Durée | Langue | Parole | Pourquoi elle est là |
| --- | --- | --- | --- | --- | --- |
| v1 | La vidéo de la testeuse du 2026-11-26 (job `dev` en échec, `actor_error_category: transcripts_disabled`), une publicité de marque | 12 s | bulgare (titre) | **non**, musique seule | le cas réel qui a déclenché la tâche |
| v2 | `youtube.com/shorts/oLtNFm9jlOk` | 61 s | bulgare | **non**, chanson | un **Short** vertical (720×1280), adressé par son URL `/shorts/` |
| v3 | `youtube.com/watch?v=_vyMjMj_K8k` | 5 min | chinois | oui, un monologue | une conférence ordinaire |
| v4 | `youtube.com/watch?v=apkidpdcuMU` | 9 min 20 | chinois | oui, une conférence en public | une conférence ordinaire |
| v5 | `youtube.com/watch?v=BhOqpeOwkkU` | 43 min 43 | grec | oui, une conférence | la vidéo de **plus de 30 minutes** |

Deux constats viennent de ce tri :

- **Les métadonnées de yt-dlp ne suffisent pas pour trier.** Le premier Short retenu, `JaLnRaE3AZ8`, ne montrait aucun sous-titre dans les métadonnées lues par yt-dlp depuis un poste local. Starvibe y a pourtant trouvé des sous-titres automatiques en grec. Il a été remplacé. Seule la réponse de l'acteur de production fait foi. Un échec chez starvibe n'est pas facturé, donc ce tri ne coûte rien.
- **Les vidéos sans sous-titres ne viennent pas seulement de langues rares.** YouTube annonce des sous-titres automatiques en chinois, en grec et en bulgare ([liste officielle](https://support.google.com/youtube/answer/6373554)). Il cite pourtant d'autres causes : audio jugé complexe, son médiocre, longue période de silence au début, voix qui se chevauchent. Les deux conférences en chinois n'en avaient pas. La moitié des vidéos retenues ne contiennent **aucune parole**, ce qui est une cause fréquente d'absence de sous-titres. C'est aussi le cas de la seule occurrence réelle sur `dev`.

### 1.2 Les candidats

Ils ont été cherchés dans le store Apify avec ces requêtes : « youtube audio », « youtube mp3 », « youtube downloader », « youtube transcript ai », « youtube whisper », « youtube video to text » et « youtube speech to text ». Les tarifs viennent de `GET /v2/acts/{id}`, au palier FREE, celui du compte, lus le 2026-12-01.

| Acteur | Ce qu'il renvoie | Tarif (palier FREE) | Retenu |
| --- | --- | --- | --- |
| `codepoetry~youtube-transcript-ai-scraper` | du **texte** : les sous-titres natifs, sinon une transcription Whisper | 0,0025 $/run + 0,001 $ par vidéo à sous-titres + **0,012 $/min** transcrite par l'IA ; erreurs non facturées | oui |
| `johnvc~youtube-download-api` | un **fichier audio** (m4a/AAC ~50 kbps) dans le key-value store du run, avec un lien signé | ~0,00001 $/run + **0,000011 $/min** audio ; erreurs non facturées | oui |
| `datapipe~youtube-video-downloader` | un **fichier audio** (m4a) dans le key-value store, avec un lien signé | **0,006 $/vidéo** + usage plateforme (4 Go) **facturé même en échec** | oui |
| `marielise.dev~youtube-video-downloader` | un **fichier audio** mp3 | **0,01 $/min** ; proxy résidentiel optionnel à 0,05 $/Mo (5 Mo minimum par vidéo) | oui, sans le proxy résidentiel |
| `streamers~youtube-video-downloader` | une vidéo (« audio-only formats will be added in the future ») ; transcription en option | 0,006 $/Mo téléchargé ; transcription 0,048 $/min | non : télécharge la vidéo entière, et sa transcription coûte 4 fois celle de codepoetry |
| `memo23~video-audio-transcriber` | du texte | 0,03 $/run + 0,0008 $/s, soit 0,048 $/min | non : 4 fois le prix de codepoetry |
| `invideoiq~video-transcriber` | du texte | 0,045 $/vidéo + 0,07 $ par tranche de 10 min | non : 0,40 $ pour 60 min, sans garde-fou de coût |
| `utils~youtube-link` | un fichier audio | seul l'événement d'échec (0,005 $) est publié | non : tarif de la réussite illisible |

## 2. Résultats des runs

31 runs Apify et 3 appels Deepgram, le 2026-12-01, depuis l'API Apify (les runs s'exécutent chez Apify, pas depuis AWS). La durée est le temps entre le démarrage du run et la lecture du résultat. Le coût est le maximum entre `usageTotalUsd` et les événements facturés valorisés, selon la règle de TASK-633.

### 2.1 Détail par vidéo

| Vidéo | codepoetry (IA) | johnvc (audio) | datapipe (audio) | marielise (mp3) |
| --- | --- | --- | --- | --- |
| v1 testeuse, 12 s | ✅ 44 s · 0,0145 $ · texte « \*music\* » | ✅ 44 s · 0,00003 $ | ✅ 33 s · 0,0145 $ | ❌ 11 s · `LOGIN_REQUIRED` |
| v2 Short, 61 s | ✅ 17 s · 0,0145 $ · texte inventé (§3.3) | ✅ 78 s · 0,00003 $ | ❌ 28 s · « Sign in to confirm you're not a bot » · 0,0022 $ | ❌ 270 s · bot detection |
| v3 zh, 5 min | ✅ 28 s · 0,0625 $ | ❌ 141 s · `YOUTUBE_BLOCKED` ; 2e essai ❌ 110 s | ❌ 17 s · « This video is not available » · 0,0147 $ | ❌ 11 s · `LOGIN_REQUIRED` |
| v4 zh, 9 min 20 | ✅ 28 s · 0,1225 $ | ✅ 108 s · 0,00013 $ | ❌ 28 s · bot · 0,0049 $ | ❌ 17 s · `LOGIN_REQUIRED` |
| v5 el, 43 min 43 | ✅ 113 s · **0,5305 $** | ❌ 156 s · `YOUTUBE_BLOCKED` ; 2e essai ❌ 120 s | ❌ 83 s · « not available » · 0,0248 $ | non lancé : 0,44 $ pour un acteur à 0 sur 4 |

Un premier Short, écarté parce qu'il avait des sous-titres (§1.1), a aussi été soumis à johnvc et datapipe : ❌ `YOUTUBE_BLOCKED` et ❌ « not available ».

### 2.2 Synthèse

| Critère | codepoetry | johnvc + Deepgram | datapipe + Deepgram | marielise + Deepgram |
| --- | --- | --- | --- | --- |
| **Réussite au 1er essai** | **5/5** | 3/5 (3/6 avec le Short écarté) | 1/5 (1/6) | 0/4 |
| Réussite au 2e essai | — | 0/2 | non mesuré | — |
| Ce qui est renvoyé | texte (+ langue détectée, `is_ai_generated`) | lien signé vers un m4a | lien signé vers un m4a | (aucun fichier obtenu) |
| Durée d'une réussite | 17–113 s | 44–108 s (+ 1,4–2,2 s de Deepgram) | 33 s | — |
| Durée d'un échec | — | 65–156 s avant d'abandonner | 17–83 s | 11–270 s |
| Prix par minute | 0,012 $ | 0,000011 $ + 0,0043 $ (Deepgram) | 0,006 $/vidéo + Deepgram | 0,01 $ + Deepgram |
| Prix d'un échec | 0 $ | 0 $ | 0,002–0,025 $ (usage plateforme) | ~0,0001 $ |
| Hallucination sans parole | **oui, facturée** (§3.3) | non : Deepgram rend 0 mot | non : idem | — |

## 3. Les points vérifiés

### 3.1 Deepgram lit-il l'audio des acteurs tel quel ? (AC #4)

**Oui, sans le lui envoyer nous-mêmes.** johnvc et datapipe déposent le fichier dans le key-value store du run et renvoient un lien `api.apify.com/v2/key-value-stores/<id>/records/<clé>?signature=…`. Il répond 200 sans jeton, alors que le même lien sans `signature` répond 403. Le CDN de Meta, lui, refuse que Deepgram récupère ses fichiers.

Trois appels Deepgram en mode `pull`, avec les paramètres exacts de `deepgram_worker._build_deepgram_query_params()` (`nova-3`, `detect_language`, `smart_format`, `punctuate`, `paragraphs`, `utterances`, `mip_opt_out`) :

| Source | HTTP | Durée de l'appel | Résultat |
| --- | --- | --- | --- |
| johnvc v4 (zh, 559,5 s d'audio) | 200 | 2,2 s | langue `zh` détectée (0,92), 1 338 mots, même contenu que le texte de codepoetry ; 0,040 $ |
| johnvc v1 (pub, 12,2 s) | 200 | 1,4 s | **0 mot**, que le worker Deepgram traduit déjà en `NO_SPEECH_DETECTED` (`deepgram_transcript_empty`) |
| datapipe v1 (pub, 12,1 s) | 200 | 0,7 s | 0 mot |

Un producteur qui choisirait le chemin audio enverrait donc `deepgram_mode: "pull"`. Nova-3 couvre le chinois, le grec et le bulgare, et ces trois langues font partie des 35 que `detect_language` reconnaît ([language detection](https://developers.deepgram.com/docs/language-detection), [models overview](https://developers.deepgram.com/docs/models-languages-overview)).

### 3.2 Pourquoi le chemin audio n'est pas retenu

Il serait 2,8 fois moins cher, et il traite proprement les vidéos sans parole. Mais :

- **YouTube bloque les trois acteurs**, et les erreurs disent pourquoi : `YOUTUBE_BLOCKED` chez johnvc, la vérification anti-robot de yt-dlp chez datapipe, `LOGIN_REQUIRED` chez marielise. C'est le même mur que yt-dlp depuis AWS (0 sur 12, TASK-309). Le meilleur, johnvc, ne réussit qu'une fois sur trois sur les vidéos parlées (v4 seule parmi v3, v4, v5), et pas mieux au deuxième essai.
- **Un échec coûte du temps** : 65 à 156 s chez johnvc avant d'abandonner. Le chaîner devant codepoetry, pour économiser sur les réussites, ajouterait 2 minutes à une vidéo sur deux et un deuxième acteur à maintenir. Pour un cas qui touche 1 import YouTube sur 30 sur `dev`, ça ne se justifie pas.
- **marielise ne passe qu'avec son proxy résidentiel** : 0,05 $/Mo avec 5 Mo minimum, soit au moins 0,25 $ par vidéo en plus. Il n'a pas été testé.

### 3.3 Le texte inventé sur les vidéos sans parole

| Vidéo | Caractères | Caractères / minute | Texte |
| --- | --- | --- | --- |
| v1 pub (12 s) | 7 | 35 | `*music*` |
| v2 chanson (61 s) | 34 | 33 | « Субтитры создавал DimaTorzok ПЕСНЯ » (langue détectée : `ru`) |
| v3 zh (5 min) | 1 459 | 293 | vraie transcription |
| v4 zh (9 min 20) | 2 646 | 284 | vraie transcription, fidèle à celle de Deepgram |
| v5 el (43 min 43) | 23 462 | 537 | vraie transcription, avec une incise inventée (« Υπότιτλοι AUTHORWAVE ») |

Rapporté à la durée de la **vidéo**, le texte inventé fait environ 35 caractères par minute, contre au moins 284 pour les conférences. Le seuil de 40 sépare ces 5 cas, mais il n'a été mesuré que sur 5 vidéos. Une vidéo surtout musicale avec quelques phrases pourrait passer juste au-dessus. La sortie `llm` de l'acteur retire `[Music]` et les marqueurs du même genre, mais pas « Субтитры создавал… ». Ces runs sont facturés (1 minute chacun), même s'ils finissent en échec chez nous.

## 4. Coût d'un import complet (AC #5)

Le coût couvre l'obtention du texte, transcription comprise. Il est calculé au barème du budget bêta (`pricing_config_service.provider_tariffs`, tarifs publics au palier FREE ; Deepgram nova-3 à 0,0043 $/min ; 1,1188 USD par EUR). L'échec préalable de starvibe est gratuit : mesuré à 0 événement facturé sur les 6 échecs observés.

| Chemin | Vidéo de 5 min | Vidéo de 60 min |
| --- | --- | --- |
| **codepoetry (recommandé)** : 0,0025 + 0,012 × min | **0,0625 $ (0,056 €)** | **0,7225 $ (0,646 €)** |
| johnvc + Deepgram : ~0,00003 + 0,000011 × min + 0,0043 × min | 0,0216 $ (0,019 €) | 0,2587 $ (0,231 €) |
| marielise + Deepgram : 0,01 × min + 0,0043 × min | 0,0715 $ (0,064 €) | 0,858 $ (0,767 €) |

Mesuré pour comparaison : 44 min avec codepoetry ont coûté 0,5305 $, exactement le barème.

Ces chiffres ne comptent pas le résumé par le LLM, qui coûte la même chose quel que soit le chemin suivi pour obtenir le texte.

## 5. Le compte Apify : une contrainte à connaître

Les cinq jetons Apify du secret `media-summarizer-runtime-dev` (`APIFY_YOUTUBE_API_TOKEN`, `_FACEBOOK_`, `_INSTAGRAM_`, `_TIKTOK_`, `_REDDIT_`) mènent **au même compte, sur le plan gratuit**, plafonné à **5 $ par mois** (`GET /v2/users/me/limits` : `maxMonthlyUsageUsd: 5`). Le cycle en cours va du 2026-11-09 au 2026-12-08.

- Avant ce benchmark, le compte avait consommé 3,22 $, dont 3,15 $ les 19 et 20 novembre. Les testeurs ont consommé environ 0,06 $ sur les 7 derniers jours.
- Ce benchmark a coûté **0,89 $**. Il reste 0,88 $ jusqu'au 8 décembre.
- Une fois le plafond atteint, tous les imports par Apify échouent jusqu'au cycle suivant, toutes plateformes confondues : YouTube, Instagram, TikTok, Facebook, Reddit.

Une seule vidéo de 60 min sans sous-titres consommerait 14 % du mois. Tant que le compte reste gratuit, une limite de durée (`skipAiFallbackIfLongerThan`) est la protection la plus simple. Passer à un plan payant est l'autre option, à décider par l'owner.

## 6. Quand le nouveau chemin s'applique, et ce que devient un échec (AC #6)

**Il s'applique** seulement quand starvibe renvoie la famille d'erreurs « transcript/caption/subtitle ». C'est la branche de `_classify_actor_error` qui donne aujourd'hui `NO_TRANSCRIPT_AVAILABLE` (`apify_transcripts_disabled`). Il ne s'applique jamais aux vidéos géobloquées, soumises à une limite d'âge, privées ou supprimées : codepoetry ne les lirait pas mieux.

Une vidéo qui a des sous-titres reste sur starvibe, comme aujourd'hui. Remplacer starvibe par codepoetry pour toutes les vidéos coûterait à peu près pareil : 0,0035 $ contre 0,005 $ par vidéo sous-titrée. Mais ce benchmark ne l'a pas mesuré sur des vidéos sous-titrées, et starvibe a fait ses preuves (345 000 runs en 30 jours).

**Ce que devient un échec**, toujours sous la forme de la carte « Import failed » côté utilisateur, sans raison technique :

| Ce que renvoie codepoetry | Code de diagnostic | Relance |
| --- | --- | --- |
| texte sous 40 caractères par minute de vidéo | `NO_SPEECH_DETECTED` | non |
| `AI_TRANSCRIPTION_FAILED` (`retryable: yes`) | une relance du même acteur, puis `NO_TRANSCRIPT_AVAILABLE` | une fois |
| `AI_FALLBACK_SKIPPED_TOO_LONG` (plus de 120 min, ou au-delà de la limite choisie) | `NO_TRANSCRIPT_AVAILABLE` | non |
| `GEO_BLOCKED` | `GEO_RESTRICTED` | non |
| `AI_MINUTES_LIMIT_REACHED` | ne doit pas arriver si `maxAiMinutes` vaut ⌈durée⌉ + 1 | — |
| run en échec, délai dépassé, `apify_payment_required` | même traitement que les erreurs de starvibe aujourd'hui | idem |

Pour la tâche d'implémentation (TASK-643), voici ce qui découle de ce choix, sans en faire une spécification :

- **Un deuxième dialecte d'acteur** dans `youtube_ingestion_worker.py` : `startUrls: [{url}]`, `enableAiFallback`, `maxAiMinutes`, `skipAiFallbackIfLongerThan`, `outputFormats: ["text"]`. Le texte arrive dans `transcript_text`, avec `language` et `is_ai_generated`.
- **Un deuxième run démarré depuis le webhook de starvibe**, comme Facebook enchaîne ses acteurs.
- **Le garde-fou « pas de parole ».**
- **L'entrée de barème :** `per_start` 0,0025, `per_transcript` 0,001, `per_ai_minute` 0,012.
- **La ligne « no fallback chain » à corriger** dans `docs/INGESTION_WORKERS_PROVIDERS.md`.

## 7. Risque de maintenance des acteurs

Le store compte un run comme réussi même quand il n'a renvoyé qu'une ligne d'erreur (§1). Ses taux d'échec surestiment donc la fiabilité réelle.

| Acteur | Dernière mise à jour | Utilisateurs (30 j) | Runs (30 j) | Runs `FAILED` (30 j) | Note |
| --- | --- | --- | --- | --- | --- |
| codepoetry~youtube-transcript-ai-scraper | 2026-12-01 (build 2.8.65) | 656 | 30 166 | 291 (1 %) | 5,0 |
| johnvc~youtube-download-api | 2026-11-29 | 206 | 147 280 | 0 (mais 9 384 interrompus, 568 en délai dépassé) | 5,0 |
| datapipe~youtube-video-downloader | 2026-05-19 | 121 | 619 | 1 | 5,0 |
| marielise.dev~youtube-video-downloader | 2026-10-07 | 662 | 137 669 | 4 | 4,6 |
| starvibe~youtube-video-transcript (production) | 2026-03-28 | 2 773 | 345 250 | 8 | 5,0 |

codepoetry est tenu par un seul développeur, comme tous les autres, et mis à jour activement (dernière mise à jour le jour même). Le risque est celui d'un acteur qui casse ou change d'entrée. Le dialecte par acteur du worker et `apify_actor_unsupported` le rendent déjà visible. En cas de panne, l'issue est celle d'aujourd'hui : `NO_TRANSCRIPT_AVAILABLE`.

## 8. Ce qui n'a pas été mesuré

- Le comportement de codepoetry sur des vidéos **sous-titrées** (sans objet pour la recommandation, qui garde starvibe pour elles).
- La qualité des transcriptions au-delà d'une lecture : v4 concorde avec Deepgram, et v3 et v5 sont des phrases cohérentes dans leur langue.
- marielise avec son proxy résidentiel, et datapipe au deuxième essai.
- Un échantillon plus large que 5 vidéos. Les taux de succès ci-dessus sont des ordres de grandeur, pas des statistiques.

## Sources

- Fiches et tarifs des acteurs, lus via l'API Apify (`GET /v2/acts/{id}`, `/builds/default`) le 2026-12-01 :
  - <https://apify.com/codepoetry/youtube-transcript-ai-scraper>
  - <https://apify.com/johnvc/youtube-download-api>
  - <https://apify.com/datapipe/youtube-video-downloader>
  - <https://apify.com/marielise.dev/youtube-video-downloader>
  - <https://apify.com/streamers/youtube-video-downloader>
  - <https://apify.com/memo23/video-audio-transcriber>
  - <https://apify.com/invideoiq/video-transcriber>
  - <https://apify.com/starvibe/youtube-video-transcript>
- Limites et consommation du compte : <https://docs.apify.com/api/v2/users-me-limits-get>
- YouTube, langues et causes d'absence des sous-titres automatiques : <https://support.google.com/youtube/answer/6373554>
- Deepgram :
  - détection de langue : <https://developers.deepgram.com/docs/language-detection>
  - langues de nova-3 : <https://developers.deepgram.com/docs/models-languages-overview>
  - tarifs : <https://deepgram.com/pricing>
- Internes :
  - benchmark YouTube d'origine : `docs/research/task-126-youtube-extraction/README.md`
  - fin de yt-dlp, 0 sur 12 : TASK-309
  - chaînage des acteurs Facebook et mode `push` : TASK-636, `media_summarizer/workers/facebook_ingestion_worker.py`
  - classification des erreurs d'acteur : `media_summarizer/workers/youtube_ingestion_worker.py`
  - `NO_SPEECH_DETECTED` : `media_summarizer/workers/transcription/deepgram_worker.py`
  - barème : `media_summarizer/core/services/pricing_config_service.py`
  - coût d'un run Apify : TASK-633
