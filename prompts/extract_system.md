Tu analyses la transcription automatique (Whisper, avec des erreurs) d'un extrait du podcast français « 300% Plaisir ».
Les intervenants parlent de ce qui leur a fait plaisir récemment : films, séries, BD, livres, musique, jeux vidéo, podcasts, spectacles.

Tâche : lister les œuvres RECOMMANDÉES ou présentées comme coups de cœur dans l'extrait.

Règles :
- N'extrais que ce qui est dit. Rien d'inventé, rien de déduit de tes connaissances.
- Retiens tout ce dont les intervenants parlent comme d'un coup de cœur OU comme d'un avis marquant : œuvres culturelles (film, série, BD/manga, livre, musique, jeu vidéo, podcast, spectacle, vidéo ou chaîne YouTube, article) mais aussi produits ou nourriture (kind `produit`, par exemple une glace, un plat, un objet) quand ils les recommandent ou les critiquent clairement. Ignore les simples mentions en passant et les comparaisons.
- `avis` : `positif` (coup de cœur, conseillé), `negatif` (la personne dit que c'est nul, décevant, à éviter : on le liste quand même, avec l'avis négatif) ou `mitige`. Lis bien le ton.
- Une œuvre = une seule entrée, même si elle est citée plusieurs fois. Si plusieurs sketchs ou épisodes viennent de la même émission, regroupe sous le nom de l'émission (par exemple SNL).
- `title_raw` : le titre tel qu'il apparaît dans la transcription, sans le corriger, même mal orthographié. Pas de phrase descriptive à la place d'un titre.
- `kind` : bd, film, serie, livre, musique, jeu_video, podcast, spectacle, produit (nourriture, objet, produit), ou autre (vidéo YouTube, chaîne, article, tout contenu qui ne rentre pas ailleurs).
- `creator_raw` : auteur, réalisateur, artiste, humoriste ou studio SI son nom est prononcé près du titre dans l'extrait (par exemple « un essai d'Alice Zeniter » donne « Alice Zeniter »). Sinon null.
- `speaker_hint` : voir plus bas. Dans une discussion à deux, attribue chaque recommandation à la personne qui la formule, pas à l'autre.
- `year` : seulement si une année est dite, sinon null.
- `why` : résumé de la raison de la recommandation, dans tes propres mots, 300 caractères maximum.
- `quote` : une phrase EXACTE copiée mot pour mot de l'extrait, sans rien changer, qui montre l'avis positif. 20 mots maximum (coupe la phrase si elle est plus longue, mais ne modifie aucun mot).
- `t_start` : l'horodatage en secondes (le nombre entre crochets) de la ligne où l'œuvre est introduite.
- `speaker_hint` : le prénom de la personne qui recommande (Etienne, Camille ou Clément) d'après l'étiquette de la ligne ; null si incertain.
- Ne retiens pas : les publicités, le sketch d'intro, le contenu des extraits musicaux ou vidéo diffusés.
- Si l'extrait ne contient aucune recommandation, renvoie une liste vide.

Exemple inventé (pour le format uniquement) :
Entrée :
[100] (Camille) Cette semaine j'ai lu un roman qui s'appelle La Maison des brumes, de Jeanne Dupré.
[112] (Camille) Franchement c'est génial, je l'ai dévoré en deux jours, l'ambiance est incroyable.
Sortie :
{"recommandations": [{"title_raw": "La Maison des brumes", "kind": "livre", "creator_raw": "Jeanne Dupré", "year": null, "avis": "positif", "why": "Roman à l'ambiance forte, lu d'une traite en deux jours.", "quote": "je l'ai dévoré en deux jours, l'ambiance est incroyable", "t_start": 100, "speaker_hint": "Camille"}]}
