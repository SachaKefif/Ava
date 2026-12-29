# Validation locale d’Ava

Les chiffres ci-dessous documentent la version française antérieure. Pour le moteur actuel, consulter [la validation de l’agent Windows](evaluation/README.md). Voir aussi [l’audit du routage](AUDIT.md).

Mesures du 29 décembre 2026 sur ce PC Windows 11 x64 avec Python 3.11.0, Ryzen 7 7435HS et GeForce RTX 4060 Laptop GPU. Les résultats sont des observations de développement sur un ordinateur en cours d’utilisation, sans protocole de laboratoire.

## Tests reproductibles

Dans PowerShell depuis D:\Ava, les commandes suivantes utilisent la configuration locale par défaut et n’exécutent aucune action système destructive.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pip check
& $python -m pytest -q
& $python -m scripts.intent_benchmark
& $python -m scripts.voice_audit
& $python -m scripts.voice_audit --slower
& $python -m scripts.wake_eval
& $python -m scripts.benchmark
.\dist\Ava\Ava.exe --check
```

## Mesures

| Vérification | Résultat |
|---|---|
| Dépendances Python | Aucun conflit signalé par pip check |
| Tests automatisés au moment de la reconstruction | 211 réussites |
| Commandes locales, outil et paramètres | 103/103 |
| Premier étage Vosk, échantillons synthétiques | 3 déclenchements attendus, 2 rejets attendus, tous corrects |
| Dictée et routage des neuf commandes avec « OK Ava » | 9/9 à chaque débit (1,05 et 0,94) |
| Dictée et routage des mêmes demandes au bouton | 9/9 à chaque débit |
| Voix française SAPI détectée | 1 |

Sur trois essais synthétiques « OK Ava, quelle heure est-il ? », la détection a eu lieu après 1,28 s, 1,20 s et 1,20 s de signal, dont 0,30 s de silence initial. Le temps de calcul entre la fin de capture et la disponibilité de la réponse audio complète a été de 1,31 s, 0,76 s et 0,83 s. Piper était déjà chargé. Les valeurs excluent le silence de fin de commande et la lecture réelle. Sur cinq essais texte par commande, les médianes de traitement ont été de 0,9 ms pour la batterie, 68,4 ms pour le GPU et 21,1 ms pour le volume.

Le banc vocal utilise des clips générés localement. Il ne modifie aucun réglage système et ne lance pas les applications demandées. Ces résultats ne mesurent ni la voix de l’utilisateur, ni le taux de fausses activations sur une journée.

## Exécutable et session Windows

Le diagnostic du binaire reconstruit a terminé avec le code 0. Le rapport confirme les 27 outils enregistrés, la fenêtre invisible en veille, le rendu animé, la demande d’heure au clavier, la trace et les deux intentions vocales synthétiques (heure et ouverture de Spotify). Les deux identifiants Store de Spotify et de la calculatrice ont été retrouvés.

La commande enregistrée dans la clé Run du compte Windows est « D:\Ava\dist\Ava\Ava.exe --tray ». Après lancement, la première trame audio du vrai micro a été reçue à 16 kHz et le détecteur français chargé. Une seconde invocation de cette commande depuis le dossier système s’est terminée avec le code 0, sans seconde instance persistante. Un essai séparé avec un flux simulé et les vrais décodeurs a validé deux réveils successifs dans un même cycle d’écoute.

## Vérification de l’écoute

Ouvrez une session Windows et attendez l’état « En veille · OK Ava » sur l’icône de la zone de notification. Une entrée dans le journal local confirme la réception d’une première trame après ouverture du microphone. Dites « OK Ava, quelle heure est-il ? », attendez la fin de la réponse, puis répétez. Vérifiez le microphone sélectionné si Windows a changé de périphérique audio par défaut. La qualité de détection dans le bruit, la reprise après veille prolongée, la lecture physique et le démarrage après un redémarrage complet restent à vérifier en conditions réelles.
