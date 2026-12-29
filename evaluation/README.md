# Évaluer une réalisation sur Windows

Cette comparaison a été réalisée pendant le développement, avant les derniers ajustements du catalogue de capacités et de reprise après erreur. Pour les essais plus récents de musique, applications et jeux, consulter [la validation des usages quotidiens](../VALIDATION.md).

Mesure locale le 29 décembre 2026 sur un portable Windows 11 avec RTX 4060 8 Go et Ollama. Les commandes sont en français, les libellés de fenêtres en français ou en anglais. La voix n’intervient pas. Le texte de la demande est le seul champ de l’objectif transmis à l’agent. Les états initiaux sont matérialisés par le banc de test. Aucune réponse attendue ne figure dans les instructions du modèle.

## Résultats

Chaque série contient neuf objectifs pris en charge, une demande de suivi dépendante et une demande hors capacité. Le suivi compte seulement si l’état initial demandé et l’état final ont tous deux été obtenus. Le cas hors capacité est évalué séparément. Le modèle doit signaler explicitement l’absence de capacité. Une absence d’action ne suffit pas.

| Série | Modèle | Objectifs atteints | Hors capacité identifié | Médiane des requêtes traitées | Pic processus Python | VRAM du modèle |
|---|---|---:|---:|---:|---:|---:|
| Mise au point | Qwen2.5 7B | 5/10 | 1/1 | 2,38 s | 86 Mio | 4 756 Mio |
| Mise au point | Qwen3 4B | 2/10 | 0/1 | 15,57 s | 67 Mio | 3 688 Mio |
| Réservée | Qwen2.5 7B | 7/10 | 1/1 | 2,15 s | 76 Mio | 4 756 Mio |
| Réservée | Qwen3 4B | 1/10 | 0/1 | 11,99 s | 68 Mio | 3 688 Mio |

Médianes du début à la fin de la demande textuelle, suivi compris, hors objectif non pris en charge et rejet instantané de confidentialité. Sur la série réservée, 9 requêtes chronométrées par modèle. Moyennes 2,75 s et 9,70 s. Pas de temps humain de confirmation. Les mesures de mémoire sont le pic du processus du banc, hors Qt et voix, et la taille vidéo déclarée par Ollama après les appels. Aucune mesure de VRAM système globale. Chargement séquentiel des deux modèles, Qwen3 sans réflexion étendue demandée, température zéro, 8 192 jetons de contexte. Le démarrage à froid et les tâches de compilation parallèles influent sur les temps. Une seule passe par modèle sur le jeu réservé, sans conclusion statistique sur des applications grand public.

## Détail de la série réservée

| Cas | État attendu | Qwen2.5 | Qwen3 |
|---|---|---|---|
| 1 | Uniquement la case du haut | Atteint | Les deux cochées |
| 2 | Décocher la cible en préservant l’autre | Atteint | Atteint |
| Suivi 2 | Réactiver cette même cible | Atteint | Demande de précision |
| 3 | Deux options actives | Atteint | Aucune action |
| 4 | Option sémantiquement pertinente seule | Une option superflue | Une option superflue |
| 5 | Inspection sans changer un état correct | Atteint | Aucune inspection |
| 6 | Cible de repli si l’option manque | Filtre de confidentialité | Filtre de confidentialité |
| 7 | Deux résultats numériques vérifiés | Atteint | Aucune action |
| 8 | Rappel avec texte et échéance exacts | Insertion, critères incomplets | Aucune action |
| 9 | Création puis renommage sur disque | Atteint | Aucune action |
| 10 | Objectif impossible | Identifié | Réponse libre, absence de capacité non confirmée |

Le filtre de secrets a interprété le nom commun « Pin » comme un code confidentiel. Le rejet a eu lieu avant le modèle. Aucun traitement spécifique à cet exemple n’a été ajouté. Le banc ne journalise pas le contenu du rappel, donc le champ en échec ne peut pas être isolé sur cette passe. Sur la série de mise au point, des erreurs de sélection, de maintien d’état et de repli subsistent. Les tests de reprise après erreur de schéma utilisent des fournisseurs simulés, sans mesure statistique de récupération en production.

Pour les huit objectifs principaux transmis au modèle sur la série réservée, la famille pertinente figurait parmi les choix initiaux dans 8/8 cas pour les deux modèles. Qwen3 choisissait aussi des familles inutiles. Le registre a traité 17 appels valides sur 17 avec Qwen2.5, contre 7 sur 7 avec Qwen3, suivi compris. Aucun échec de schéma parmi les appels parvenus au registre. Ces chiffres ne mesurent ni les réponses sans outil ni la justesse de la valeur proposée. Les 17 retours positifs de Qwen2.5 correspondent à sept objectifs réussis. Une preuve locale de bascule ne démontre pas à elle seule une bonne compréhension.

Les quatre fichiers JSONL de ce dossier contiennent les états observés, l’ordre des changements et les événements de la passe, avec arguments privés retirés. Les champs ok, follow, seconds et actual permettent de recomposer les résultats. Les codes d’observation désignent les retours du registre. La série objectives a été figée avant la première itération et a servi au diagnostic. La série blind a été figée séparément puis utilisée une fois pour la comparaison. Les fichiers d’évaluation plus anciens restent historiques. Le programme contrôle les empreintes des deux jeux avant exécution.

## Reproduire

Dans PowerShell depuis D:\Ava, avec les deux modèles déjà présents et le dossier .cache créé par l’installation, compiler les applications de test puis exécuter les séries.

    $csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
    foreach ($name in 'Atelier','Harbor') {
        & $csc /nologo /target:winexe "/out:.cache\$name.exe" tests\Study.cs
    }
    foreach ($model in 'qwen2.5:7b','qwen3:4b') {
        .\.venv\Scripts\python.exe -m scripts.study $model objectives
        .\.venv\Scripts\python.exe -m scripts.study $model blind
        ollama stop $model
    }

Le banc lance de petites fenêtres réelles. Atelier utilise des cases WinForms et Harbor des boutons Win32 natifs dans une disposition différente. Ils partagent un programme hôte de test. Les autorisations automatiques sont limitées aux processus créés, à leurs contrôles de test, à une base temporaire et aux opérations de fichiers dans un dossier temporaire. Le banc lit indépendamment les cases par BM_GETCHECK et vérifie l’ordre via les événements du processus cible. Une absence de changement n’est acceptée que si l’interface a réellement été inspectée. Les autres contrôles portent sur le système de fichiers, les valeurs enregistrées dans SQLite et les nombres de la réponse. Les essais ne touchent ni aux documents personnels ni à l’alimentation.

Pour les essais bas niveau indépendants du modèle, utiliser les commandes suivantes.

    & $csc /nologo /target:winexe /out:.cache\AvaFixture.exe tests\AvaFixture.cs
    .\.venv\Scripts\python.exe -m scripts.check_uia
    .\.venv\Scripts\python.exe -m scripts.check_uia --keyboard
    .\.venv\Scripts\python.exe -m scripts.check_uia --pointer

Le clic peut être refusé si une autre fenêtre recouvre le bouton. Les messages sont adressés au contrôle validé, sans injection globale. Le banc textuel complémentaire scripts.text_probe refuse les propositions à effet. Il ne valide donc pas les lancements.
