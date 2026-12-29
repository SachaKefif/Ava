# Évaluer l’agent Windows

Ces fichiers ne sont importés ni par le routeur ni par les invites envoyées à Ollama. Les commandes historiques de la voie rapide restent dans `tests/intents.json`. Les jeux ci-dessous ont été écrits pour cette évaluation et séparés du code applicatif. Les résultats des premiers essais ont servi à comparer les architectures. Il faudra renouveler les jeux pour une future évaluation à l’aveugle.

## Résultats du 29 décembre 2026

Les 248 tests Pytest ont réussi. Les 103 intentions historiques passent encore, avec une médiane de 31,75 µs pour l’analyse et la validation seules. Le binaire Windows reconstruit a terminé son diagnostic avec le code 0. Le rapport confirme 30 outils, le chargement UIA, les lectures système, la saisie texte, le rendu transparent et les deux exemples de voix synthétique.

| Modèle | Parcours stricts | Écarts côté modèle | Outil absent | Routage | Exécution technique | Durée médiane |
|---|---:|---:|---:|---:|---:|---:|
| Qwen2.5 7B | 20/28 | 7 | 1 | 0 | 0 | 1,36 s |
| Qwen3 4B | 6/28 | 21 | 1 | 0 | 0 | 6,69 s |

[Statuts et temps par demande](results.csv). Un passage par modèle, contexte de 8 192 jetons, maximum de 384 jetons de génération par appel, température 0,05, délai de test 80 s. Le mode de réflexion de Qwen3 est demandé désactivé. Les deux modèles ont été chargés séparément sur le GPU. Les durées incluent les appels de récupération. Le chargement initial et la construction PyInstaller concurrente peuvent affecter ces temps. Ce résultat porte uniquement sur cette configuration. Le modèle par défaut reste Qwen2.5 7B.

Sur Qwen2.5, les cas 3 et 12 ont confondu les mesures demandées. Les cas 17 et 28 n’ont pas produit la clarification attendue. Les cas 15, 20 et 27 ont donné le bon nombre par calcul arithmétique, sans suivre le parcours de conversion attendu. Le cas 27 a d’abord échoué sur une variable avant de réessayer avec une valeur numérique. Le cas 22 a corrigé une valeur d’énumération invalide. Le cas 18 demande la température CPU, absente des capacités du registre. Le succès technique d’un appel ne garantit pas la pertinence de la réponse.

Les dix propositions d’action ont donné sept plans exacts avec Qwen2.5. Le cas 3 a ajouté une mise en veille non demandée, le cas 5 contenait un argument invalide, le cas 8 proposait d’activer une fenêtre au lieu de l’agrandir. Aucune action du jeu n’a été exécutée. En usage normal, les actions d’alimentation exigent toujours une confirmation. Vérifiez la nature exacte des autorisations demandées.

L’essai UIA réel avec Qwen2.5 a abouti en trois tours. Dans la fenêtre de test, le modèle a choisi l’inspection puis réutilisé la référence du bouton. Le programme de test a vérifié le changement de titre. Ce résultat ne permet pas de présumer de la compatibilité avec toutes les applications.

## Protocole reproductible

Dans PowerShell, depuis le répertoire du projet, avec Ollama en marche et les modèles disponibles localement.

```powershell
$python = ".\.venv\Scripts\python.exe"
New-Item -ItemType Directory -Force .cache | Out-Null
& $python -m pytest -q
& $python -m scripts.intent_benchmark
& $python -m scripts.evaluate_agent
& $python -m scripts.evaluate_agent --model qwen3:4b
& $python -m scripts.evaluate_proposals
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /out:.cache\AvaFixture.exe tests\AvaFixture.cs
& $python -m scripts.check_uia
& $python -m scripts.check_uia --agent
```

- **Demandes par écrit.** Les 28 cas de `holdout.json` passent par Agent.ask, sans reconnaissance vocale. Historique réinitialisé entre les cas, stockage temporaire et aucun répertoire personnel autorisé. Les schémas sont tous visibles. Le banc n’exécute que les lectures autorisées, les calculs et les conversions. Les effets sont bloqués avant leur exécution. Le modèle ne reçoit jamais les réponses attendues.
- **Notation stricte.** Le nombre d’appels réussis, les noms, les paramètres indiqués et les résultats numériques spécifiés sont vérifiés. L’ordre des outils indépendants est libre. Les corrections intermédiaires sont admises. Un refus ou un dernier appel en échec invalide le cas. Une demande ambiguë requiert un événement de clarification, une question et aucune action. Le test ne juge pas la qualité linguistique de la question.
- **Attribution.** Capacité manquante si l’outil requis n’existe pas, routage si l’intention locale se trompe, fournisseur si l’inférence est indisponible, exécution si un outil attendu tombe en erreur technique ou dépasse le délai. Les autres écarts sont classés côté modèle, y compris les parcours mathématiques équivalents. C’est une attribution heuristique. Vérifier les traces avant de conclure à une insuffisance du modèle.
- **Actions.** Les dix demandes de `actions.json` ont été ajoutées après les changements de routage. Ce second banc mesure le premier lot d’appels natifs de Qwen2.5. Il valide les paramètres avec les schémas réels sans appeler les fonctions ni renvoyer de résultats inventés. Un modèle qui préfère découvrir une cible avant de l’utiliser peut être pénalisé. Aucun verrouillage, changement de volume ou lancement de programme ne doit être déduit du score.
- **UI Automation.** Le test ouvre une fenêtre WinForms dédiée et éphémère. Le registre ne contient que les deux outils d’accessibilité. Les confirmations du banc sont réservées à cette fenêtre et à son bouton Apercu. Le titre doit changer après l’activation. Les autorisations normales sont conservées dans Ava.

## Limites d’interaction

La découverte énumère le catalogue Windows et les processus disposant d’une fenêtre visible. La sélection par nom reste exacte pour le lancement. Un nom partiel peut servir de filtre pour récupérer le nom enregistré. Un raccourci absent du catalogue ou une application sans interface accessible peut rester introuvable.

L’inspection UIA est limitée à 300 éléments parcourus, 12 niveaux et 20 contrôles retournés. Ava ne lit pas les valeurs des champs de saisie. Elle écarte les champs marqués comme mots de passe et certains programmes et commandes sensibles. Elle ne dispose d’aucun outil pour taper du code ou envoyer des touches arbitraires. Chaque action nécessite une autorisation distincte. L’application contrôle à nouveau le processus, sa date de création, la fenêtre, l’identifiant du contrôle, le libellé et les actions disponibles. La référence expire après 120 secondes ou à la fin de la demande. Les interfaces personnalisées, les fenêtres réduites et les applications élevées peuvent être inaccessibles. L’acceptation d’une commande par UIA ne confirme pas son effet métier.
