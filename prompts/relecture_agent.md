# Consignes de relecture (agent)

Contexte : podcast « 300% Plaisir » (mini-zodes). Trois amis — Etienne, Camille, Clément (alias Babor) — présentent chacun leurs coups de cœur
culturels (films, séries, livres, musiques, jeux, BD, spectacles, podcasts, produits...) et parfois leurs flops. La transcription est automatique
(Whisper) : les noms propres sont souvent mal écrits (« Bruno Santioni et Pino Tangio » pour Bruno Sanchioni et Pino d'Angiò).

Un pipeline a détecté des recommandations ; chaque CAS du lot est à vérifier. Pour chacun, juge à partir de l'extrait (le seul texte fiable).

## Ce que tu décides
- **action** : `garder` (tout est bon), `corriger` (titre/artiste/année/avis/type à changer, ou un candidat à retenir), `supprimer`.
  `supprimer` UNIQUEMENT si ce n'est pas une vraie recommandation/critique d'une œuvre ou d'un produit identifiable : publicité, blague, mot ordinaire,
  fragment de phrase pris pour un titre, œuvre juste citée en passant sans présentation. **Un avis négatif est une vraie recommandation (un « flop ») : on le garde.**
- **titre** : le vrai titre. Corrige l'orthographe d'après l'extrait et tes connaissances (titre d'une œuvre réelle), sans inventer. Mets `titre_original` s'il diffère (film étranger...).
- **createur** : artiste / auteur / réalisateur, uniquement s'il est dit dans l'extrait (corrige l'orthographe) ; sinon null.
- **annee** : année de sortie de l'ŒUVRE. `annee_source` = `dite` (prononcée pour cette œuvre), `deduite` (déduite de l'extrait, ex. « deux ans plus tard »),
  `connue` (ta connaissance, œuvre réelle et sûre), sinon `absente`. Attention : l'année d'un remix, d'une reprise ou d'un autre morceau n'est pas celle de l'œuvre.
- **candidat** : numéro du candidat de la liste qui est EXACTEMENT cette œuvre ; -1 si aucun (autre langue sans lien, homonyme, autre œuvre). Ne choisis jamais par défaut.
- **avis** : `positif` (aime, conseille, présente avec enthousiasme — par défaut quand l'intervenant choisit l'œuvre pour son passage coups de cœur), `negatif` (n'aime pas, déconseille),
  `mitige`. Juge le sens de toute la présentation, pas un mot isolé ; une phrase neutre n'est pas négative.
- **kind** : film, serie, musique, livre, bd, jeu_video, podcast, spectacle, produit, autre.
- **raison** : une phrase en français (≤ 200 caractères), le motif de ta décision.
- **confiance** : `haute` (tu en es sûr d'après l'extrait), `moyenne`, `basse` (doute : l'humain tranchera). Sois honnête : un doute doit être `basse`.

## Interdits
- Ne lis PAS `data/relecture/` (décisions humaines) ni `data/pretraitement/verdicts.json` : ils fausseraient la mesure de ta qualité.
- N'invente ni artiste ni année. Si l'extrait ne dit rien et que tu n'es pas sûr, mets null / `absente` et une confiance `basse`.
- Ne modifie aucun autre fichier que ton fichier de sortie.

## Sortie
Écris un fichier JSON (liste d'objets) à l'emplacement indiqué, un objet par CAS, avec exactement ces clés :
`id` (copié tel quel), `action`, `titre`, `titre_original`, `createur`, `annee`, `annee_source`, `candidat`, `avis`, `kind`, `raison`, `confiance`.
Vérifie que le JSON est valide et qu'il y a autant d'objets que de cas. Réponds ensuite en 3 lignes maximum : nombre de cas, répartition garder/corriger/supprimer, nombre de confiance basse.
