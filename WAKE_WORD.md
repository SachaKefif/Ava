# Activation locale « OK Ava »

## Calibrer au poste

Dans **Réglages → Audio**, choisissez le micro intégré, activez la détection et appliquez. Rouvrez l’onglet et cliquez sur **Calibrer pendant 8 s**. Parlez à distance habituelle. Recommencez en laissant seulement le bruit et les médias habituels. La calibration n’exécute pas de demande et ne conserve aucun enregistrement. Elle mesure les maxima, sans entraîner une empreinte de votre voix.

Le premier score mesure la stabilité des hypothèses Vosk ou la confiance des mots finaux. Le second compare le signal à des références acoustiques. Ce ne sont pas des probabilités. Les maxima peuvent venir de candidats différents. Valeurs initiales de 0,60 et 0,54. Augmentez le second seuil par petits pas en cas de faux réveils. Si le premier passe souvent et le second reste trop bas, baissez prudemment le second et refaites une mesure en présence de bruit. Une séparation insuffisante justifie l’usage de Ctrl + Alt + Espace, avec détection désactivée. Le réglage de reprise est initialement d’une seconde.

## Traitement et reconstruction

Le flux WASAPI reste lié au périphérique sélectionné. Vosk français reçoit des trames de 80 ms quand le bruit de fond adaptatif est dépassé, puis une courte traîne. Une hypothèse contrainte n’est qu’une proposition. Le second étage compare un tampon de 2,56 s aux spectres de références positives et négatives, sur 24 bandes et sept échelles temporelles. Seule une proposition validée affiche la sphère. La fin estimée sert à isoler la commande avec 60 ms de marge. Les silences et une durée maximale ferment la demande. Les trames sont écartées pendant l’inférence et la synthèse, puis le détecteur est réinitialisé.

Les références sont générées au premier usage si elles sont absentes. Pour reconstruire le fichier activation-v2.npz dans le répertoire de modèles configuré, quittez Ava et lancez depuis D:\Ava la commande suivante.

    .\.venv\Scripts\python.exe -m ava.audio.verification

La liste de préparation est dans ava/audio/verification.py. Piper français et, si disponible, SAPI synthétisent les références en mémoire. Seules les caractéristiques synthétiques sont écrites. Les réalisations de Piper peuvent varier entre exécutions. C’est un vérificateur de similarité, sans réseau de détection personnalisé entraîné sur plusieurs locuteurs réels. Un tel modèle mérite une comparaison si des enregistrements consentis deviennent disponibles. Il faudrait séparer les locuteurs entre apprentissage et validation, inclure des expressions proches, mélanger des bruits à différents rapports signal/bruit et comparer les rejets à taux de fausses activations égal. Aucun gain de cette option n’est présumé.

## Correction du 30 décembre 2026

Le changement de niveau de bruit reçu avec la capture brute a révélé une fragilité du second filtre. Avec le seuil Vosk réglé à 0,30, la première hypothèse partielle pouvait consommer l’unique vérification, avant stabilisation des mots. Le détecteur attend désormais trois hypothèses partielles consécutives ou un résultat final suffisamment fiable. Il écarte les occurrences au milieu d’autres mots reconnus, en tolérant un fragment de la fin du mot de réveil dans le court tampon initial. Au début d’une prise de parole, la comparaison spectrale estime le bruit par bande et tolère davantage de variations de timbre. Si les basses fréquences dominent pendant les trois premières tranches de 100 ms, le vérificateur retire les fréquences sous 190 Hz de sa copie du signal avant de rechercher le début de la parole. La dictée reçoit toujours les échantillons d’origine. En parole continue la vérification reste stricte. La capture, le raccourci manuel et les seuils enregistrés restent inchangés.

| Signal | Résultat |
|---|---|
| 40 activations synthétiques bruitées, mêmes signaux avant et après | 5 acceptées avant, 37 après |
| 40 expressions proches de cette série | 1 fausse acceptation avant, 6 après |
| Autre passe de scripts.wake_study --configured --blind | 30/30 activations, 4/30 expressions proches acceptées et 0/15 répliques |
| Partie 2 de Boule de suif, 1 978,84 secondes puis la même lecture avec bruit | 7 puis 3 propositions, aucune activation |

Sur une passe supplémentaire, huit secondes de bruit du Realtek ont été mélangées aux voix synthétiques en mémoire, sans sauvegarde du micro. Le niveau du fond était de 1 261 RMS en unités PCM16. Avec une voix à 1 000 RMS, 12 réveils sur 20 et 1 faux positif sur 20 formulations proches. À 2 500 RMS, 17 réveils sur 20 et 4 faux positifs sur 20. Le bruit de la pièce varie selon la prise. Ces chiffres ne se comparent pas directement à une autre prise de bruit.

La première série utilise Piper et SAPI français, cinq demandes et cinq formulations proches, deux hauteurs et deux niveaux de voix, sur un bruit simulé de RMS 125 en unités PCM16. Le flux traverse le traitement de veille du Listener en mode brut. Les mesures de la deuxième série passent par le banc Vosk historique. Les deux lectures du livre ne sont pas indépendantes. Les résultats ne valident pas la détection d’un locuteur réel au micro. Une expression acoustiquement proche peut encore réveiller Ava. Utiliser la calibration avant de modifier les seuils.

## Mesures du 29 décembre 2026

| Données | Candidats | Acceptés | Mesure |
|---|---:|---:|---|
| 30 nouvelles phrases positives synthétiques | 30 | 25 | 5 rejets, soit 16,7 % |
| 30 nouvelles expressions proches synthétiques | 12 | 4 | 13,3 % de fausses acceptations |
| 15 nouvelles répliques synthétiques | 0 | 0 | 0 sur 15 |
| 70 sons système Windows, 189,14 s | 0 | 0 | aucun |
| Silence 60 s et bruit blanc simulé 90 s | 0 | 0 | aucun |
| Lecture humaine, 5 984,39 s | 146 | 0 | 0 observé par heure |
| Même lecture avec bruit ajouté | 89 | 0 | 0 observé par heure |

La lecture provient des parties 2 à 5 de [Boule de suif, enregistrement LibriVox](https://archive.org/details/bouledesuif_0904_librivox). Total traité 3 h 19 min 29 s, dont 1 h 39 min 44 s de parole distincte. Les deux passages ne sont pas indépendants. L’essai utilise le flux décodé directement, sans acoustique de la pièce. Aucun essai au micro d’une conversation naturelle, de musique ou de télévision ne permet encore de garantir ce taux en usage quotidien. Une bande sonore qui prononce réellement le mot de réveil peut l’activer.

Sur le jeu de mise au point, la première version acceptait 17/24 positifs et 6/24 expressions proches. Après ajout de contre-exemples acoustiques synthétiques, 22/24 et 4/24. Les nouvelles phrases du tableau sont séparées de ces essais, avec la même famille de voix. La trame candidate positive prenait en moyenne 10,39 ms de calcul sur cette dernière série. La latence complète inclut la durée parlée. Deux phrases continues ont déclenché à 1 280 et 1 200 ms depuis le début de la piste, avec transcriptions « ouvre Spotify » et « Baisse le volume à 30% ». Aucun effet système n’a été exécuté à partir de ces clips.

    .\.venv\Scripts\python.exe -m scripts.wake_study
    .\.venv\Scripts\python.exe -m scripts.wake_study --blind
    .\.venv\Scripts\python.exe -m scripts.wake_study .cache\neg2.mp3 .cache\neg3.mp3 .cache\neg4.mp3 .cache\neg5.mp3
    .\.venv\Scripts\python.exe -m scripts.check_pipeline

Les MP3 sont facultatifs, exclus de Git. Les fichiers source sont nommés bouledesuif_02_maupassant_64kb.mp3 à bouledesuif_05_maupassant_64kb.mp3. Le script indique le nombre de clips, les secondes, les candidats, les acceptations, les clips acceptés, le temps moyen de la trame candidate en millisecondes et le temps de calcul total en secondes.


## Contrôle avec les réglages enregistrés

La campagne principale utilise les valeurs par défaut. Une deuxième passe a repris les réglages de ce PC, seuil de détection 0,30, seuil acoustique 0,54 et bruit 50. Avec de nouvelles réalisations synthétiques, 28 réveils sur 30 ont été acceptés, ainsi que 4 expressions proches sur 30 et 0 réplique sur 15. Sur 1 978,84 secondes de lecture de la partie 2 puis le même extrait bruité, les 75 puis 39 propositions ont toutes été rejetées. Ces extraits recouvrent la première campagne et ne s’ajoutent pas à la durée indépendante. Pour répéter, ajouter --configured aux commandes de scripts.wake_study.
