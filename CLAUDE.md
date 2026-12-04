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
  explicite de guids dans `config.yaml`. Total = **46 mini-zodes**. Attention : ils ont un invité, donc peut-être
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
