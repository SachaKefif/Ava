# Comment Ava traite un objectif

## Constat et changements

| Couche | Avant | Maintenant |
|---|---|---|
| Activation | Une hypothèse de Vosk pouvait déjà afficher la sphère | Le candidat doit passer une comparaison spectrale indépendante avant la capture de commande |
| Dictée | Amorces de vocabulaire, nouvelles tentatives choisies par le routeur | Whisper français après découpe du réveil, une transcription sans liste de commandes |
| Interprétation | Expressions régulières, synonymes, priorité au chemin direct, composition prédéfinie | Interprétation locale par le fournisseur de modèle, y compris les routines, après le filtre de confidentialité |
| Découverte | Tous les schémas ou une présélection déterministe | Index sémantique des familles, schémas à la demande et découverte supplémentaire en cours de tâche |
| Bureau | Liste de programmes et quelques contrôles actionnables | Vue du bureau, processus, titres, état de premier plan, zones, valeurs, positions et interactions effectivement proposées |
| Succès | Transmission parfois assimilée à la réussite | Relecture des états pris en charge, statut distinct pour transmission, résultat inconnu et refus |
| Tests | Comparaison de noms d’outils sur phrases connues | État Windows, fichiers, base temporaire et résultats observés, objectif par objectif |

Le chemin de production ne charge plus les anciens modules commands, intents et routing. Les règles qui subsistent traitent des formats et de la sécurité, par exemple la syntaxe d’un chemin, une date après sélection de l’outil, les identifiants de paquets Windows, les processus protégés, les secrets et la phrase d’activation. Qwen reçoit les noms des routines comme données et sélectionne un identifiant valide. Le registre contrôle les étapes enregistrées et rejette la routine si elle a changé pendant la décision. Le bouton Tester reste une action explicite dans les réglages.

## Déroulement

1. Le contrôleur sépare le texte et les échantillons audio. Le raccourci manuel et la saisie clavier constituent des activations explicites. Pour la voix en veille, voir [le protocole de réveil](WAKE_WORD.md).
2. Conversation fournit les trois derniers tours utiles et au plus six souvenirs récents, marqués comme données. Les arguments privés du presse-papiers, les rappels et les opérations sur les souvenirs ne sont pas repris en historique court. Une demande de précision a une durée de vie de deux minutes. Le contexte ne donne aucun droit.
3. Discovery construit l’index depuis les outils installés. Le fournisseur Ollama sélectionne un mode et des familles. Le mode direct charge les fonctions natives avec des descriptions courtes et retourne le résultat vérifié sans demander au modèle de reformuler. Le dernier lecteur utilisé avec succès peut figurer dans le contexte, sans inventaire des sessions. La recherche de musique et la lecture relèvent de deux familles distinctes. Le modèle peut demander une famille supplémentaire avec decouvrir. L’agent utilise les appels natifs pour les outils généraux. La sélection sur une vue UIA est contrainte à des opérations que la vue propose. Aucun texte d’application ne devient une fonction.
4. Le modèle peut combiner lectures indépendantes et étapes dépendantes. Une opération avec effet est exécutée à la fois. Après un changement UI, un plan court reste valide uniquement si la référence visée a changé d’état et le reste de la vue est resté stable. Sinon le modèle réobserve. L’agent n’a pas à connaître toutes les étapes à l’avance.
5. Le registre valide les types et les bornes, applique la politique, puis ouvre une exécution bornée. Une erreur de schéma fournit les champs et contraintes. Pour une proposition individuelle rejetée avant tout effet, Qwen peut corriger une fois les paramètres en utilisant le schéma du registre. Cette correction repasse par les mêmes contrôles. Un refus ou un délai dépassé arrête la séquence. La déduplication porte sur les arguments validés et séparément sur le contrôle déjà utilisé. Le nombre de décisions est configurable, avec un plafond de douze appels par demande.
6. Les adaptateurs relisent volume, luminosité, média, présence ou géométrie de fenêtre, état d’un contrôle, existence ou déplacement d’un chemin. Les valeurs sont des preuves locales. La réponse d’action reprend les retours du registre. Le statut submitted décrit uniquement une transmission au navigateur, à Spotify, à Windows ou à un gestionnaire de document. Un modèle peut arrêter trop tôt. Un retour positif ne garantit pas la satisfaction de tous les critères sémantiques.
7. Le diagnostic volatile affiche transcription, scores, famille, appels, observations filtrées, codes, reprise et durées. Les identifiants et états de contrôle y sont préférés aux titres et libellés privés. Aucun raisonnement interne n’est enregistré. Le contrôleur Qt relie écoute, transcription, observation, réflexion, exécution et synthèse aux opérations. Le rendu s’arrête en veille.

## Primitives Windows

| Primitive | Contrat |
|---|---|
| applications | Catalogue AppsFolder, programmes ouverts, filtre et pagination. Les adaptateurs de paquets et chemins Windows complètent la découverte dynamique. |
| observer_bureau | Au plus 18 fenêtres avec titre borné, processus, premier plan et réduction |
| inspecter_interface | Titre exact ou processus unique, filtre de nom, moitié de fenêtre ou référence. Au plus 300 nœuds parcourus et 20 contrôles renvoyés. |
| agir_controle | Référence temporaire liée au processus, à sa création, à la fenêtre et au RuntimeId. Invoke, Toggle, SelectionItem, clic local au centre d’un bouton natif visible ou flèches sur curseur ou liste compatibles. |
| creer_onglet | Contrôle du navigateur en dehors des documents, vérification de l’identité et de la sélection du nouvel onglet. |
| saisir | Champ accessible identifié par le processus, la fenêtre et le RuntimeId. Vérification du texte par relecture locale sans historique. |
| raccourci | Sélection et déplacement du curseur dans un contrôle de texte Win32, vérification par EM_GETSEL. |
| observer_image | Extension facultative de perception visuelle. Un fournisseur local doit être fourni à build avec vision. Capture ponctuelle en mémoire d’une fenêtre autorisée au premier plan. Seules les descriptions bornées sont exposées. |

Le modèle texte ne reçoit aucun pixel. Aucun moteur de vision supplémentaire n’est livré ou évalué. Les essais utilisent des interfaces accessibles. Les jeux, surfaces graphiques personnalisées, fenêtres élevées et vues sans éléments UIA exploitables restent des limites.

## Autorité et extension

Les contrôles sensibles, les fenêtres protégées et les champs secrets sont filtrés. Les opérations locales réversibles classées dans le registre se font sans confirmation. Les lectures privées, les actions sensibles ou externes et les interactions génériques nécessitent une confirmation en français. Après une observation non fiable susceptible de suggérer une cible, Ava conserve une vérification humaine. Les bancs d’essai activent confirm_local pour maintenir leurs restrictions même sur les actions courantes. Une autorisation expire après 60 secondes. Les références expirent en 120 secondes, sont confinées à la demande et ne peuvent pas être réutilisées par une autre méthode. La cible est contrôlée à nouveau après consentement. Les opérations du navigateur et les autres programmes peuvent avoir des effets externes. Un libellé trompeur reste possible. L’utilisateur doit lire la confirmation. Aucune saisie arbitraire, exécution de script, élévation ou commande de terminal n’est proposée.

Pour ajouter une capacité, déclarer la fonction typée dans un module installable et fournir Capability avec famille, prérequis, effet, limite et risque au décorateur du registre. Les extensions sans métadonnées sont sensibles par défaut. Définir les preuves minimales qu’elle renvoie, son contrôle d’accès et ses tests. Le point de composition est ava/runtime.py. Une alternative à Ollama fournit chat et, pour le parcours complet, select, choose_ui, effects et is_advice. Le routage ne dépend d’aucune phrase des jeux d’évaluation.
