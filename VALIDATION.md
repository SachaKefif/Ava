# Ava en usage quotidien

## Décision par Qwen et vérification sur Windows, 31 décembre 2026

Qwen2.5 7B local, température du banc à zéro, demandes écrites en français. Aucune phrase du banc dans le code de décision. Le profil de production, le micro, Whisper, le réveil et le rendu de la sphère restent inchangés.

### Effets constatés

| Banc | Réussite | Contrôle indépendant |
|---|---:|---|
| `scripts.check_playback` | 16/16 | Session multimédia Windows isolée et muette, lecture de l’index de piste et de l’état du lecteur. Trois derniers tours avec historique. |
| `scripts.check_french` | 9/9 | Profil Chrome temporaire, décompte des onglets, horloge du PC, champ WinForms relu, sélection et position du curseur vérifiées, nouveau titre après clic. |
| `scripts.check_desktop` | 7/7 | Navigation entre onglets, lecture, lien, fermeture d’un onglet, lancement de la Table des caractères, mémoire utilisée, réduction et fermeture de la fenêtre d’essai. |

Ces bancs restreignent les actions aux cibles de test. L’autorisation automatisée dans ces environnements isolés ne teste pas le clic humain dans les confirmations. Les essais ont été effectués avec le code Python sur Windows. Chaque demande du banc musical a pris entre 0,89 et 1,75 s. Les demandes de création d’onglet seules ont pris entre 2,20 et 3,86 s, avec une reprise sur paramètre invalide. Certaines séries tournaient pendant d’autres contrôles. Ces durées excluent la dictée et la synthèse.

Pour reproduire, utiliser l’environnement de développement et les dépendances facultatives des scripts. Compiler la fenêtre de test dans `.cache` avant la série graphique.

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /out:.cache\AvaFixture.exe tests\AvaFixture.cs
$env:PYTHONPATH = '.cache\player;.'
& .\.venv\Scripts\python.exe -m scripts.check_french
& .\.venv\Scripts\python.exe -m scripts.check_desktop
& .\.venv\Scripts\python.exe -m scripts.check_playback
```

### Propositions d’outils sur les demandes françaises

Le test `tests/test_natural.py` envoie uniquement les demandes au modèle local. Il remplace l’exécution par un enregistreur, valide les schémas puis compare les outils, l’ordre et les arguments indiqués dans le fichier. Les inspections intermédiaires du bureau et de l’interface sont ignorées. Les résultats simulés n’ont pas la richesse des observations réelles. Un test Pytest vert indique que la mesure a été effectuée. Le score s’interprète séparément.

| Série | Appels conformes | Médiane |
|---|---:|---:|
| Même série de développement avant modification | 33/48 | 1,05 s |
| `evaluation/natural.json` après modification | 43/48 | 0,93 s |
| `evaluation/validation_fr.json` créée après les corrections de raisonnement | 13/16 | 0,91 s |

La suite complète avec les deux variables d’environnement activées a terminé ses 176 tests en 100,16 s. Lors de ce deuxième passage, les scores étaient de 43/48 (médiane 0,95 s) et 14/16 (0,91 s). Le premier cas de la seconde série n’a plus produit de sélection superflue. Les scores du tableau sont ceux des premiers passages séparés. Une température nulle ne garantit pas la répétabilité de toute la chaîne.

Le diagnostic `Ava.exe --check` s’est terminé avec un code nul. Les 41 modules Ava embarqués ont été comparés aux sources. Le diagnostic a vérifié la palette et la sphère, l’horloge par appel natif, les réglages, le catalogue, les mesures locales et deux activations suivies d’une transcription sur voix synthétique. Le journal après redémarrage confirme le premier bloc audio du micro intégré à 16 kHz sans capture Bluetooth.

Sur les 48 cas, deux créations d’onglet ont déclenché des propositions supplémentaires. Une ouverture de site a été prise pour une consultation, une combinaison batterie et pause est restée incomplète et deux lectures ont été proposées dans l’ordre inverse. Sur les 16 nouveaux cas, le modèle a proposé une sélection superflue après création d’onglet, omis le lancement après consultation de l’heure et proposé des lectures inutiles face à une consigne d’inaction. La proposition concernant le presse-papiers n’a pas été exécutée. Le registre de production exige une confirmation avant cet accès.

En conversation, le calcul 12 × 7 a donné 84, puis 80 après soustraction et 16 après division. Les paramètres invalides de la division ont été corrigés par le modèle. La lecture du volume suivie d’une remarque indirecte a conduit à une proposition de baisse. Sans contexte, la même remarque a demandé une précision. Les changements de volume ont été refusés par le banc. Les ouvertures de Spotify ont été testées en proposition uniquement pendant cette série. Le lecteur de test Windows est indépendant de Spotify.

Les essais de service utilisent des réponses Google simulées, avec Qwen local et lecture réelle de la batterie. Aucun compte de production n’a été consulté. Le contrôle vocal utilise Piper en mémoire, sans mesure de la voix de l’utilisateur, du micro physique ni du son Bluetooth.

```powershell
$env:AVA_PROBE = '1'
$env:AVA_LIVE_LLM = '1'
& .\.venv\Scripts\python.exe -m pytest -q -s
```

## Bureau, navigateur et services du 31 décembre 2026

Windows 11 et Qwen2.5 7B inchangés. Les tests ci-dessous utilisent des demandes écrites en français. Les durées incluent l’inférence locale et les contrôles après action, hors dictée et temps de décision humaine. La température du banc est fixée à zéro.

| Objectif | Vérification sur le bureau | Durée |
|---|---|---:|
| Sélectionner un onglet et consulter l’heure | Titre de la fenêtre Chrome et lecture de l’horloge | 4,28 s |
| Basculer vers un autre onglet et lire la page | Nouveau titre et texte provenant de la page | 2,31 s |
| Suivre un lien nommé | Adresse relue et titre de la destination | 2,34 s |
| Fermer uniquement l’onglet ciblé | Disparition de sa référence, autre onglet toujours ouvert | 2,50 s |
| Démarrer la Table des caractères et lire la RAM | Exécutable Windows et mesure mémoire | 3,97 s |
| Réduire cette application | État réduit de la fenêtre | 1,23 s |
| Fermer cette application | Disparition de la fenêtre créée | 1,05 s |

Les sept objectifs ont abouti lors de la dernière passe de `python -m scripts.check_desktop`. Le script utilise Chrome installé, un profil temporaire distinct et des pages de test en boucle locale. Il empêche la suspension du rendu des fenêtres recouvertes pour ce test uniquement. Lors d’essais sans ces options, l’accès au contenu a été intermittent, y compris après activation de l’onglet. La consultation de pages et le suivi de liens dépendent donc du navigateur et de la visibilité de son contenu. Les onglets de l’utilisateur, les sites authentifiés et les autres navigateurs n’ont pas servi au test. L’application livrée ne modifie aucun paramètre du navigateur.

Le catalogue a résolu 43 entrées dont la cible est un chemin local enregistré par Windows, auparavant écartées à cause du séparateur de chemin. Ce nombre ne représente pas autant de lancements vérifiés. La Table des caractères a été identifiée par son exécutable sans alias défini dans Ava. Les contrôles natifs de la fenêtre de test ont également réagi à l’invocation d’un bouton et au passage d’un curseur de 4 à 5. Les dix commandes de `scripts.check_playback` ont réussi sur un lecteur isolé, médiane 1,12 s.

Pour reproduire les 162 tests, définir `$env:AVA_LIVE_LLM='1'` puis lancer `python -m pytest -q` dans l’environnement du projet. Sans cette variable, le scénario qui nécessite Ollama est ignoré. Le scénario utilise Qwen, l’agent complet et la batterie réelle du PC. Il lit un extrait de mail, crée un événement de 45 minutes le lendemain à 16 h 30 et vérifie la batterie. Les réponses HTTP de Gmail et Google Agenda sont simulées dans ce test. Les tests ont validé le retour local OAuth et le rejet d’un mauvais état, ainsi que l’écriture, la lecture et la suppression d’une entrée temporaire dans le Gestionnaire d’identifiants Windows. L’autorisation depuis un véritable compte Google, la livraison de mails et la synchronisation de calendrier restent à vérifier. Aucun message réel envoyé.

Le diagnostic `Ava.exe --check` est sorti avec le code 0. Les 40 modules Ava du paquet correspondaient aux sources. La présence des outils du navigateur et des réglages de connexion, les dates françaises, le rendu et la demande écrite de l’heure ont été vérifiés. Pour les deux essais synthétiques, le réveil a fonctionné. Avec Whisper Base du diagnostic, la question sur l’heure a donné « Quelle aurait-il ? ». Un essai complémentaire à partir des sources, avec Whisper Small sur CPU selon les réglages du poste, a produit « Quelle heure est-il ? » et « Ouvres Spotify. ». Aucun test avec une personne parlant dans le micro. Au redémarrage, la capture intégrée à 16 kHz était active sans Bluetooth.

## Réveil, choix d’outil et autorisations du 30 décembre 2026

Le poste utilise Qwen2.5 7B et, pour la dictée sur CPU, Whisper Small. Les résultats du [test de réveil](WAKE_WORD.md) et du [contrôle de capture Realtek](MICROPHONE.md) couvrent des étapes différentes.

- 141 tests automatisés réussis. Les essais de permissions couvrent les actions locales sans dialogue, les opérations sensibles, les demandes provenant de données non fiables et la présentation des confirmations.
- Sur 18 requêtes simples passées en texte avec le contexte de dictée, Qwen a proposé la fonction attendue dans les 18 cas sans inspecter une fenêtre. La liste comprend lancement de Spotify, calculatrice, jeu, musique, batterie, heure, volume et fermeture. Les effets ont été bloqués par le banc de test. L’heure et la batterie dans la même question ont déclenché deux lectures. Une demande explicite sur un contrôle visuel a bien proposé une inspection.
- Pour trois variantes de lancement de Spotify avec changement de volume, le premier outil proposé est le lancement de l’application. Le banc a refusé cette première action, la suite reste à vérifier.
- Activité réelle avec `python -m scripts.check_playback` et un lecteur Windows isolé et muet. Dix changements sur dix vérifiés par relecture de la piste ou de l’état, un appel média par commande. Médiane 1,10 s de la demande écrite au contrôle de l’effet sur la dernière passe, hors dictée. Une passe antérieure a pris 13,8 s pour sa première demande.
- Huit essais synthétiques en mode brut avec les réglages enregistrés et deux voix françaises. Les huit réveils ont fourni un extrait à Whisper. Les demandes de calculatrice, de changement de musique et d’heure ont été correctement transcrites avec les deux voix. « Lance Spotify » a été mal transcrit deux fois. Aucun ordre issu de ces extraits n’a été exécuté.

Le contrôle intégré de l’exécutable a réussi sur « OK Ava, ouvre Spotify » et « OK Ava, quelle heure est-il ? » avec la configuration de diagnostic et des phrases synthétiques. Le binaire installé contient les 36 modules Ava vérifiés. Au redémarrage en arrière-plan, le journal confirme la réception des premières trames du micro intégré à 16 kHz, sans Bluetooth. Le réveil à la voix de l’utilisateur reste à vérifier.

## Historique avant les corrections du 30 décembre

Mesures locales du 29 décembre 2026 sous Windows 11, RTX 4060 Laptop 8 Go, Ollama et Qwen2.5 7B. Les trois niveaux de mesure sont distincts. Un réveil peut réussir alors que la dictée échoue. Un appel bien choisi peut échouer sur la machine. Les résultats d’exécution ci-dessous utilisent des demandes écrites en français et un contrôle indépendant de l’état Windows. Ils excluent la dictée et le délai humain de confirmation.

## Ouvrir et fermer une application ou un jeu

| Demande | Vérification | Temps |
|---|---|---:|
| Ouvre la calculatrice. | Nouvelle fenêtre du paquet Calculatrice | 2,16 s |
| Ferme la calculatrice. | Disparition de cette fenêtre | 1,45 s |
| Lance le jeu Solitaire. | Nouvelle fenêtre de Microsoft Solitaire Collection | 4,38 s |
| Ferme le jeu Solitaire. | Disparition de cette fenêtre | 1,94 s |

Quatre objectifs atteints sur quatre. Le banc refuse d’intervenir sur une instance préexistante. Il vérifie le paquet Windows et le processus, y compris derrière une fenêtre hôte du Store. Il autorise uniquement une ouverture attendue puis la fermeture normale de la fenêtre créée. Aucun processus n’est tué. L’apparition d’une fenêtre ne prouve ni le début d’une partie ni le fonctionnement avec Steam, Epic ou un autre lanceur.

## Changer de musique

Un lecteur Windows réel, isolé et muet, expose trois pistes silencieuses aux commandes multimédias de Windows. Le banc vérifie l’index de piste et l’état de lecture. Il refuse toute action visant un autre lecteur. La session Spotify personnelle n’a pas servi de cible. Chaque essai commence sans historique de dialogue. Le lecteur et la file de lecture restent ouverts.

| Demande | État obtenu | Temps |
|---|---|---:|
| Passe à la musique suivante. | Piste 2 en lecture | 1,69 s |
| Reviens au titre précédent. | Piste 1 en lecture | 1,47 s |
| Mets la musique en pause. | Piste 1 en pause | 1,34 s |
| Relance la lecture. | Piste 1 en lecture | 1,25 s |
| J’en ai assez de ce morceau, passe au suivant. | Piste 2 en lecture | 1,52 s |
| C’était mieux avant, tu peux remettre le morceau précédent ? | Piste 1 en lecture après une tentative d’inspection | 3,44 s |
| Change de musique, celle-ci ne me plaît pas. | **Échec**, aucune action, piste 1 inchangée | 1,51 s |
| Retourne à la chanson d’avant. | Piste 1 en lecture | 1,50 s |
| Tu peux suspendre le morceau en cours ? | Piste 1 en pause | 1,48 s |
| Remets la musique, s’il te plaît. | Piste 1 en lecture | 1,39 s |

Neuf objectifs atteints sur dix, médiane 1,49 s sur les dix essais. Les quatre dernières formulations ont été réservées à la passe finale, avec trois réussites. Dans le septième cas le modèle n’a émis aucun appel. L’appel direct de diagnostic a ensuite changé la piste pour rétablir l’état initial du huitième essai. Cette correction est exclue du score. Les confirmations du banc sont strictement limitées au lecteur de test et à l’effet attendu. Dans Ava, une confirmation reste nécessaire pour chaque changement.

## Distinguer une mauvaise décision d’une erreur de dictée

La sonde textuelle a obtenu les propositions attendues sur 9/9 demandes, avec une médiane de 1,41 s. Trois lectures de l’heure ont renvoyé la date et l’heure du PC. Les six propositions concernant Spotify, la piste suivante, le volume et la calculatrice ont été bloquées avant effet. Le catalogue Windows contenait Spotify et la calculatrice. Une proposition de lancement de Spotify ne démontre aucun changement de lecture.

Pour comparer les dictées, Piper a synthétisé 16 demandes avec « OK Ava ». Le détecteur en a transmis 15. Les mêmes échantillons acceptés ont été soumis aux deux modèles Faster Whisper sur CPU INT8. L’égalité porte sur les mots après normalisation de casse, d’accents et de ponctuation. Une faute d’accord suffit à perdre un point. La première dictée inclut le chargement. Les médianes excluent la première dictée. La charge du PC peut varier.

| Whisper | Transcriptions exactes | Première dictée | Médiane à chaud |
|---|---:|---:|---:|
| Base | 8/15 | 1,10 s | 0,58 s |
| Small | 9/15 | 3,26 s | 1,91 s |

Sur ces extraits, Small a rétabli la question de l’heure et a déformé le nom Minecraft. Les deux ont mal transcrit la pause et la piste précédente. Une autre synthèse de « Ouvre Spotify » a donné « Ouvres pour tu filles » avec Base. Les réalisations de synthèse varient entre exécutions.

## Du réveil à la première action proposée

Une deuxième série compare la décision de Qwen2.5 7B à température zéro sur les mêmes signaux pour les deux dictées. Le banc présente seulement la dictée au modèle. Il refuse les effets, écarte les lectures de catalogue et de bureau, et compare le nom et l’argument principal de la première proposition restante à une étiquette externe. Une clarification ne vaut aucun point. Les 16 demandes sont comptées, y compris « Tu peux couper la musique ? » rejetée au réveil. Ce sont des cas de diagnostic, pas un jeu inédit.

| Groupe de demandes | Base | Small |
|---|---:|---:|
| Spotify, Calculatrice et Solitaire, ouvertures et fermetures | 5/5 | 5/5 |
| Piste suivante, pause et reprise | 2/3 | 3/3 |
| Heure, Discord, piste précédente et Minecraft | 1/4 | 2/4 |
| Écouter autre chose, monter le son, couper la musique et identifier le titre | 2/4 | 2/4 |
| **Total des premières propositions attendues** | **10/16** | **12/16** |

Small gagne sur l’heure, Discord et la pause. Il perd sur Minecraft, transcrit « Lansminkraft ». La piste précédente devient « Pas sous titre précédent » avec les deux modèles. « Je voudrais écouter autre chose » a été correctement transcrit deux fois sans appel. Pour cette demande ouverte, le banc attend la piste suivante, même si une précision sur les goûts serait légitime. Les variations de synthèse et les petits effectifs limitent la portée des chiffres. Deux premières passes non appariées sur les huit premières phrases avaient donné 5/8 et 7/8 avec les réglages enregistrés.

Sur ce poste, Small est maintenant actif sur CPU pour privilégier les actions usuelles, avec un surcoût médian de dictée de 1,34 s dans la première comparaison. Pour retrouver la dictée plus rapide, choisir **Réglages → Audio → Modèle Whisper → base**, puis **Appliquer**. Le modèle de raisonnement reste Qwen2.5 7B.

## Autres contrôles

- 117 tests Pytest réussis en 6,35 s lors de la dernière passe. Ruff a validé le code et le format des 77 fichiers Python contrôlés. Les tests isolés utilisent des doubles pour les refus, annulations, erreurs et limites. Leur nombre ne représente pas un taux de réussite en conditions réelles.
- Les API Windows ont fourni l’heure, le processeur, le GPU, la batterie, la mémoire, les disques, le volume, la luminosité, la session média et le catalogue d’applications. Une application absente a donné l’erreur attendue. Ces lectures ne testent aucun changement physique.
- PyInstaller a produit D:\Ava\dist\Ava\Ava.exe avec son dossier _internal. Le diagnostic de cet exécutable a confirmé la veille invisible, le rendu transparent animé sur NVIDIA, UI Automation, les 31 outils enregistrés, le micro intégré disponible, la requête textuelle et le diagnostic de session. Le journal de fonctionnement a confirmé la réception de trames à 16 kHz depuis le micro intégré. Aucun test de qualité stéréo Bluetooth n’en découle.
- En cours de développement, sur [la série réservée de généralisation](evaluation/README.md), Qwen2.5 7B a atteint 7 objectifs sur 10 contre 1 sur 10 pour Qwen3 4B. Les interactions graphiques dans ce banc isolent la capacité à observer une interface inconnue et à vérifier son état. Les chiffres ne prédisent pas le contrôle d’un jeu ou d’un lecteur grand public.
- Avec les seuils de ce PC, [le test de réveil](WAKE_WORD.md) a accepté 28/30 positifs synthétiques et 4/30 expressions proches. Aucun réveil sur les deux passages de 1 978,84 secondes de lecture française avec et sans bruit. Une validation avec la voix de l’utilisateur, son micro, ses enceintes et les bruits de jeu reste nécessaire. La calibration est dans Réglages → Audio.

## Reproduire sur ce poste

Depuis D:\Ava dans PowerShell, avec Ollama et les modèles locaux disponibles. Le test d’applications ouvre réellement deux fenêtres et demande leur fermeture. Les tests vocaux utilisent des signaux en mémoire. Aucun modèle de dictée n’est téléchargé à l’exécution.

    $p = '.\.venv\Scripts\python.exe'
    & $p -m pytest -q
    & $p -m scripts.check_windows
    & $p -m scripts.text_probe
    & $p -m scripts.check_daily_apps
    & $p -m scripts.compare_speech
    & $p -m scripts.daily_voice

Sur une nouvelle installation, ajouter le modèle optionnel avec la commande suivante avant la comparaison.

    & $p scripts\models.py --whisper small

Pour le lecteur de test, installer au besoin ses dépendances complémentaires dans un dossier isolé. Le lecteur muet peut momentanément devenir la session multimédia courante de Windows.

    uv pip install --python $p --target .cache\player winrt-Windows.Media.Playback winrt-Windows.Media.Core winrt-Windows.Media winrt-Windows.Media.Control
    $previous = $env:PYTHONPATH
    try {
        $env:PYTHONPATH = '.cache\player;.'
        & $p -m scripts.check_playback
    } finally {
        $env:PYTHONPATH = $previous
    }

Voir aussi [l’audit et les primitives](AUDIT.md) et [l’installation, la compilation et les réglages](README.md).
