# 300% Plaisir — Index des recommandations

## Objectif
Transcrire les **mini-zodes** du podcast *300% Plaisir* et produire, pour chaque épisode, la liste
**qui a recommandé quoi** : une BD, un film, une série, un livre, de la musique, un jeu… bref, tout ce qui
leur a fait plaisir récemment (l'œuvre elle-même n'est pas forcément récente).

Les épisodes longs (1 h 20 – 1 h 30) sont **hors périmètre** au départ. On pourra les ajouter plus tard.

## Le format d'un mini-zode (ce qui rend le projet faisable)
- Durée : moins de 20-25 min. Ça permet de les distinguer des épisodes longs par la durée (seuil à confirmer,
  par exemple < 30 min) et/ou par le titre dans le flux.
- **Intro quasi identique** d'un épisode à l'autre.
- **Trois intervenants, toujours les mêmes**, qui passent l'un après l'autre, **pas toujours dans le même ordre**.
- Entre deux intervenants, une **petite transition (jingle) quasi identique**.
- Chaque intervenant présente une ou plusieurs recommandations, et les deux autres réagissent.

Donc : on découpe chaque épisode avec l'intro et les transitions, puis on identifie l'intervenant de chaque segment,
puis on extrait ses recommandations.

## Données du flux (vérifiées le 2026-12-04)
- **Flux** : `https://feeds.acast.com/public/shows/300-plaisir` — c'est bien un flux RSS Acast valide (HTTP 200,
  135 `<item>`, MP3 en enclosure). Pas besoin de chercher ailleurs.
- **Intervenants** (les 3 reviennent dans chaque mini-zode) :
  - **Etienne Lautrette** (« Etienne »)
  - **Camille Fievez** (« Camille »)
  - **Clément** (alias **Babor Lelefan**, « Babor »)
  Prévoir ces variantes dans les regex de passage de relais, dans l'`initial_prompt` et dans le prompt d'extraction.
- **Mini-zodes = les « bonus »** : titre `300% Bonus #N : <titre>` (regex `^300% Bonus #(\d+)`), durée ~15-16 min.
  44 items correspondent (#1 à #42, avec **#23 et #38 en double** : le numéro n'est donc PAS une clé unique,
  utiliser le `guid`). Le champ `itunes:episode` est vide : le numéro vient du titre.
  `itunes:episodeType` vaut `bonus` pour les plus anciens et `full` pour les récents : ne pas s'y fier.
- **Épisodes longs (hors périmètre)** : titres `NN - …` (ex. `87 - … ft. <invité>`), 1 h environ.
- **2 mini-zodes au titre atypique (confirmé par le user, DANS le périmètre)** : `Bonus cinéphile ft. Pastor` (17 min) et
  `Bonus ornithophile ft. Adrien Ménielle` (16 min). Pas de `#N` : les repérer par regex `^Bonus \w+ ft\.` ou par liste
  explicite de guids dans `config.yaml`. Total initial = 46, **réduit à 44 le 2026-12-05** : les 2 bonus à invité (0044, 0109) sont des extraits d'autres émissions, retirés du périmètre par le user (type `invite` dans `ingest.py`, fichiers déplacés dans `data/hors_perimetre/`). Idée pour plus tard : un palmarès des jeux de ces bonus. Attention : ils ont un invité, donc peut-être
  un intervenant de plus et/ou une structure différente (à vérifier à l'écoute avant de les passer dans `segment.py`).
- **Hors périmètre, courts mais sans recommandations** : `FAQ "300% Boosters"` (19 min) et `300% en approche` (0:21, bande-annonce).
- **Intros toujours identiques** dans ce flux : bon gabarit pour la détection audio de l'étape 3.
- **Pilotes à choisir** (3 à 5, d'époques différentes) : proposition = #3 ou #4 (début 2026), un du milieu
  (#20-#25, dont un doublon pour tester), #38, et #42 (le plus récent). **À valider avec le user.**

## Règles de travail
- **Ne jamais lancer un LLM (local ou API) sans validation du user.** Sans `--run`, un script n'affiche que son
  plan : nombre d'appels, tokens estimés.
- Chaque étape est un script indépendant, **idempotent et reprenable** : ce qui est déjà fait est sauté, et
  `--force` refait.
- Ne jamais committer : `data/`, `.env`, `.venv/`, l'audio, les transcriptions.
- **Publication** : jamais de transcription complète. Seulement des titres, des résumés écrits dans nos propres
  mots et des citations verbatim de 25 mots maximum.
- Valider chaque étape sur les épisodes pilotes avant de la lancer sur tout le corpus.
- Langue du code : Python ; commentaires, docstrings et messages en français.

## Stack technique (reprise du projet JB Show Index, éprouvée)

### Environnement
- Windows 11, GPU **RTX 5070 Ti**. Python dans un venv `.venv`.
- Config centrale dans `config.yaml`, clés secrètes dans `.env` (chargé par un petit module `env.py` sans dépendance).
- Tests : `pytest` dans `tests/`.

### 1. Ingestion — `ingest.py`
- `feedparser` lit le flux RSS et écrit `data/episodes.json` (manifeste : guid, titre, date, durée, URL du MP3, description).
- `requests` télécharge les MP3 dans `data/audio/`, avec un User-Agent générique, une pause polie de 2 s entre
  requêtes, un timeout de 60 s et 3 essais. Un MP3 est complet si sa taille vaut le `Content-Length` ; sinon le
  téléchargement reprend avec `Range`.
- Numéro d'épisode : celui du flux s'il existe, sinon le rang chronologique (à vérifier sur ce flux).
- Optionnel : l'API YouTube Data v3 (officielle), si une playlist existe avec des chapitres. Dans JB Show, les
  chapitres YouTube ont servi de bornes de sujets ; ici ils pourraient donner les changements d'intervenant gratuitement.

### 2. Transcription — `transcribe.py`
- **faster-whisper 1.2.1** (CTranslate2 4.9), modèle **`large-v3`**, `float16`, `device="cuda"`. `large-v3` est
  meilleur que `turbo` sur les noms propres.
- `BatchedInferencePipeline` avec `batch_size: 16` (environ 50× le temps réel sur la 5070 Ti),
  `beam_size: 5`, `language="fr"`, `vad_filter=True`, **`word_timestamps=True`**. En mode lots, les segments font
  environ 28 s, donc les horodatages précis viennent des mots.
- `initial_prompt` : une phrase de contexte (« 300% Plaisir, recommandations culturelles de … ») suivie des noms
  des intervenants et, si possible, de titres d'œuvres probables. Ça aide beaucoup sur les noms propres.
- **Pièges connus** :
  - **PyAV doit être en 17.1.0** : la version 19 est incompatible avec faster-whisper.
  - Les DLL CUDA viennent des wheels pip `nvidia-cublas-cu12` et `nvidia-cudnn-cu12`. Sous Windows, il faut
    ajouter leurs dossiers `bin` au chemin de chargement (`os.add_dll_directory`) avant de créer le modèle.
- Sortie : `data/transcripts/NNNN.json` = `{episode, model, prompt, segments:[{start,end,text,words}], timing}`.
  Le temps de transcription est journalisé pour chaque épisode.
- Option `--clip debut,fin` pour tester sur un extrait, avec une sortie à part.

### 3. Découpage par intervenant — `segment.py` (nouveau, cœur du projet)
On le fait sur l'**audio**, qui est plus fiable que le texte pour un jingle.
1. **Gabarits** : on extrait une fois à la main, depuis un épisode pilote, l'intro et la ou les transitions,
   rangées dans `data/refs/*.wav`. Garder plusieurs variantes si le jingle a changé au fil du temps.
2. **Détection** : `librosa` calcule un mel-spectrogramme (ou une enveloppe d'onsets), puis on fait une
   corrélation croisée normalisée entre le gabarit et l'épisode, avec un seuil de score et une distance minimale
   entre deux détections. Résultat attendu : 1 intro + 2 transitions, soit 3 segments.
   Si le nombre de transitions n'est pas celui attendu, l'épisode va dans `review_queue`.
3. **Qui parle dans chaque segment** : on combine deux indices.
   - **Texte** : présentation ou passage de relais dans la transcription (« à toi X », « moi cette semaine… »).
     Le LLM de l'étape 4 le relève.
   - **Voix** : on enregistre chacun des 3 intervenants avec environ 1 min de voix propre, on calcule son
     empreinte vocale (ECAPA via `speechbrain`, ou `pyannote` / WeSpeaker), puis la similarité cosinus sur des
     tranches de chaque segment. Le **locuteur majoritaire** est le recommandeur (les deux autres ne font que réagir).
   - Si les deux indices sont en désaccord, ou si la confiance est faible, l'épisode va dans `review_queue`.
   - La diarisation complète (`pyannote`, jeton Hugging Face) n'est qu'un plan B : on n'en a pas besoin si les
     jingles suffisent.
- Sortie : `data/segments/NNNN.json` = `[{index, t_start, t_end, speaker, speaker_conf, method}]`.

#### Constats sur les 6 pilotes (2026-12-04) — corrigent les hypothèses ci-dessus
- **Pas de jingle entre intervenants.** Chaque intervenant enregistre seul, le montage est un collage sec (pas de
  silence ni de musique aux jonctions). Seule l'**intro** est commune : un sketch d'environ 50 s (« Excusez-moi la
  team… on te fera une story, t'inquiète »), identique dans les 6 épisodes. Les gabarits audio de jingle sont donc
  inutiles ; `segment.py` fonctionne sur la **voix**.
- **Les voix sont très séparables** : similarité cosinus ECAPA 0,81-0,96 pour un même intervenant d'un épisode à
  l'autre, < 0,25 entre intervenants. Empreintes dans `data/refs/voix.npz`, intervalles de référence dans `config.yaml`.
- **Deux structures** : (a) 3 monologues, un par intervenant, sans réaction (0050, 0122, 0124, 0134) ;
  (b) épisodes « mixtes » où deux intervenants discutent ensemble (0090 Clément+Camille puis Etienne seul ;
  0092 Etienne seul puis Camille+Clément). Le « locuteur majoritaire = recommandeur » ne marche que pour (a) ;
  pour (b) il faut un recommandeur par recommandation (extraction avec `speaker_hint` + voix).
- **Publicités Acast insérées dynamiquement** : pré-roll (0124, 0134 : jusqu'à ~85 s) et post-roll (~35 s). Les
  durées/horodatages dépendent donc du MP3 téléchargé. À exclure de l'extraction (segments `autre`).
- **Ordre des intervenants variable** (ex. 0050 : Clément/Etienne/Camille ; 0134 : Camille/Clément/Etienne).
- **Ouverture typique de chaque intervenant** : « Salut la team, ici votre Babor préféré », « Salut les abonnés
  premium »… utile comme indice texte.
- Le HEAD d'Acast renvoie un `Content-Length` faux : ne se fier qu'au GET (déjà géré dans `ingest.py`).
- Transcription : ~50× le temps réel (≈ 20 s par épisode). Empreintes ECAPA sur CPU, ~1 min par épisode.
- Limite de validation : 4 des 6 pilotes ont servi à calculer les empreintes ; **0090 et 0092 sont les seuls tests
  hors échantillon** (résultats plausibles, à confirmer à l'écoute).

#### Avancement (2026-12-04)
- Les 46 mini-zodes sont téléchargés, transcrits, découpés, extraits (`qwen3:14b`, 1re passe `extract.py` + 2e passe `affiner.py`)
  et validés (`valider.py`) : 244 recommandations après fusion des doublons, 170 « sûres » (confiance >= 0,8), 74 à relire.
- `valider.py` produit `data/validation/review_queue.json` : recommandations douteuses, oublis probables, blocs longs sans
  reco, alertes de découpage, pubs probables. Le score mesure la cohérence, PAS la justesse du titre (ex. « blend » à 1,0).
- Le gros modèle `qwen3:30b-a3b` n'a pas fait mieux que le 14b (plus lent, citations moins fidèles) : on reste sur le 14b.
- Reste à faire : normalisation des titres (TMDB déjà testé OK via `.env` ; MusicBrainz, Open Library, AniList, IGDB),
  relecture de `echantillon_a_verifier.md` pour mesurer le taux d'erreur réel, écoute des épisodes à découpage douteux.
- `lot.sh N` enchaîne extraction + 2e passe + validation sur les N prochains épisodes découpés.

### 4. Extraction des recommandations — `extract.py`
- LLM local via **Ollama** (API HTTP, `http://localhost:11434`), modèle **`qwen3:14b`** (celui de JB Show ;
  à revalider). Prévoir aussi un backend API Claude pour comparer sur les pilotes.
- **`num_ctx` explicite (16384)** : la valeur par défaut d'Ollama **tronque le contexte sans prévenir**.
  `num_predict: 4096`.
- Un mini-zode fait moins de 25 min, soit environ 5 000 tokens : **pas besoin de fenêtrage**. On fait **un appel
  par segment d'intervenant**, et on passe le texte avec une ligne par phrase, chacune préfixée de son horodatage
  absolu : `[1234] phrase`.
- Sortie JSON stricte : un schéma **pydantic** sert de `format` Ollama, et la réponse est validée par le même modèle.
- Prompt dans `prompts/extract_system.md` : n'extraire que ce qui est dit ; `title_raw` recopié tel qu'entendu,
  jamais corrigé ; un exemple inventé pour montrer le format.
- Schéma d'une recommandation :
  `{title_raw, kind (bd|film|serie|livre|musique|jeu_video|podcast|spectacle|autre), creator_raw|null,
    year|null (seulement si dit), why (résumé ≤ 300 car., nos mots), quote (verbatim ≤ 25 mots), t_start}`.
  Garder aussi le recommandeur détecté dans le texte (`speaker_hint`) pour le recouper avec l'étape 3.
- Sortie : `data/extractions/<modèle>/NNNN.json`, reprenable segment par segment.

#### Liens vers l'audio (2026-12-04)
- Décision du user : **outil de relecture (privé, local)** = extrait joué directement depuis `data/audio/` (t_titre − 10 s → + 20 s, pas de décalage de pub) ;
  **site public** = lien vers Acast uniquement, après vérification du départ à un instant donné.
- Page d'épisode Acast : `https://shows.acast.com/300-plaisir/episodes/<guid>` — aucun paramètre de temps trouvé dans la page.
- Lecteur intégré `https://embed.acast.com/$/<showId>/<guid>` : pas de paramètre `t=`, mais il implémente **player.js** (postMessage :
  `setCurrentTime`, `play`, `getCurrentTime`). À tester : iframe + `playerjs` → `setCurrentTime(t_titre + ~65 s - 15 s)`.
- `valider.py` fournit `t_titre` (instant où le titre est dit, fichier téléchargé) pour 235/244 recos ; le décalage de pubs (~65-95 s) est à ajouter pour le public.

#### Relecture, application, site, export (2026-12-05)
- **Normalisation** (`normalize.py`) : cascade alias > API > similarité. Pour la musique, l'artiste est cherché dans le texte (« titre de <Nom> ») et MusicBrainz est interrogé avec titre + artiste. Années dites repérées (`annees_texte`).
- **Relecture** : `relecture.py` + `relecture.html` (serveur local 127.0.0.1:8765, lecteur d'extrait t_titre−10 s → +20 s depuis `data/audio/`, volume 20 % mémorisé, décisions dans `data/relecture/decisions.json`, écriture atomique). Une décision humaine passe toujours avant le reste.
- **Pré-relecture par agents Claude** (pas par le LLM local) : le 14b local est trop faible pour juger (3 cas sur 7 justes, confiance inutilisable ; `pretraiter.py` conservé comme essai abandonné). `preparer_lots.py` crée des lots de ~25 cas (`data/pretraitement/lots/`), un sous-agent par lot suit `prompts/relecture_agent.md` et écrit `data/pretraitement/agent/lot_NN.json` ; `fusionner_verdicts.py` les fusionne. Calibrage sur 23 cas tranchés à la main : confiance **haute = 6/6 justes** ; moyenne/basse = à relire. Les verdicts haute sont appliqués automatiquement, le reste est proposé dans l'outil.
- **Application** : `appliquer.py` (sans LLM) -> `data/final/recommandations.json` : humain > agent (haute) > pipeline sans alerte ; le reste « en attente », non publié. `decalage_pub_s: 70` dans `config.yaml`.
- **Site** : `build_site.py` génère un site statique dans `site/` (gitignoré, **local seulement** tant que les créateurs n'ont pas donné leur accord). Les boutons « ▶ mm:ss » ouvrent la page Acast de l'épisode (pas de lien mp3 direct ; l'heure est approximative, tooltip explicatif). Serveur : `python -m http.server 8010 -d site`.
- **Export** : `exporter.py` (--plan, --sans-audio, --seulement-audio, --restaurer) -> `dist/` (gitignoré), jamais d'écrasement, `.env` exclu.
- Chaîne de mise à jour après relecture : `python appliquer.py && python build_site.py`.
- Reste à faire : trancher ~53 cas (+ 99 moyenne / 27 basse selon filtre), oublis probables (14, sans verdict), suppressions proposées (agent), résumés à reprendre (erreurs de transcription), questions de publication (accord des créateurs).

#### RÈGLE : les maquettes sont la source de vérité du site (décision du user, 2026-12-05)
- Les maquettes validées sont dans `maquettes/*.dc.html` (+ `canvas.json`) et publiées dans l'artefact « 300% Plaisir — maquettes du site »
  (slug `f9dfc81a-c96e-4e58-baf9-2ce766a38dcc`). `build_site.py` doit **les reproduire fidèlement** (mise en page, textes, composants, couleurs, polices).
- **Avant de toucher au site** : relire les fichiers de `maquettes/` ; **après** : comparer le rendu aux maquettes avant de le présenter.
- **Toute modification du site demandée par le user = modifier d'abord les maquettes** (fichiers `maquettes/` puis republier l'artefact), puis le site. Jamais l'un sans l'autre.
- Écarts connus et assumés : voir `maquettes/ECARTS.md` (à tenir à jour).

#### Thème sombre (2026-12-05)
- `theme.py` = palette claire/sombre unique (variables CSS) pour le site principal, le site v2 et les maquettes sombres. `python maquettes/generer_sombre.py` régénère `maquettes/*-sombre.dc.html` (4 écrans publics) depuis les maquettes claires : **toute modif de maquette = relancer ce script**, puis republier l'artefact (fichiers sous `project/`). Détails : `maquettes/ECARTS.md`.

### v2 Haiku — test à côté (2026-12-05), dossier `v2_claude/`
- Fork indépendant : lit `data/transcripts` et `data/segments` en lecture seule, écrit uniquement dans `v2_claude/`. Le pipeline qwen/relecture et `site/` ne sont pas touchés.
- Modèle `claude-haiku-5-5` via l'API (clé `ANTHROPIC_API_KEY` dans `.env`, jamais dans le chat). `extraire.py` : plan sans `--run`, plafond de sécurité 1 €, coûts dans `v2_claude/data/couts.json`. 4 passes par épisode (`oeuvres`, `negatifs`, `sujets`, `unique`), prompts dans `v2_claude/prompts/`.
- `fusionner.py` (fusion des 3 passes + votes) -> `comparer.py` (compare à `data/relecture/decisions.json`, page `comparaison.html` à trancher) -> `construire.py` (`v2_claude/data/final.json`, `deformations.md`, `a_relire.md`) -> `v2_claude/build_site.py` (réutilise `build_site.py`, donc les maquettes) -> `v2_claude/site/` (`python -m http.server 8011 -d v2_claude/site`).
- Résultat : 44 mini-zodes, 176 appels, **0,43 €** ; 200 recommandations publiables (16 flops), 36 titres déformés listés, 32 œuvres douteuses et 88 sujets sans œuvre écartés du site. Sur 21 décisions manuelles : 3 passes retrouvent 18, passe unique 15.
- Citation gardée seulement si retrouvée mot pour mot dans la transcription. Les sujets (coups de gueule, anecdotes) ne sont pas affichés (pas de place dans les maquettes).
- Épisodes longs (1 h 20-1 h 30, avec invité, jeux et jingles) : piste non lancée. Idée : détection audio des jingles + découpage Haiku en séquences + passe par jeu + classification globale ; test d'abord sur 3 épisodes dont l'utilisateur connaît les jeux. Cache de prompt (transcription en premier) intéressant surtout pour ces longs épisodes (~25-30 % d'économie).
