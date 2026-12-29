# « OK Ava » en local

À la connexion Windows, Ava se place dans la zone de notification et attend les premières données du micro avant d’afficher « En veille · OK Ava ». Un seul détecteur [Vosk](https://alphacephei.com/vosk/models) utilise le modèle small-fr-0.22. Sa grammaire contient « ok ava » et des exemples proches à distinguer. En cas d’échec, Ava réessaie de charger le détecteur après dix secondes ou de rouvrir le micro après cinq secondes. Le réglage **Couper le micro** reste prioritaire et persiste entre les sessions.

Une trame dure 80 ms. Après détection, le système conserve jusqu’à 2,56 s de prélecture pour ne pas couper « OK Ava, ouvre Spotify ». Il attend la fin de parole et lance seulement alors Faster Whisper avec filtrage vocal. La transcription doit commencer par la formule reconnue. Une seconde passe peut vérifier certaines confusions phonétiques. Sans ce préfixe, aucune commande vocale issue de la détection n’est lancée. Le bouton Parler et le raccourci contournent volontairement le préfixe. L’écoute est suspendue pendant le traitement et la lecture, puis brièvement après la réponse.

## Calibrer

1. Dans **Réglages → Audio**, choisissez le micro, activez la détection, réglez initialement le seuil sur **0,60** et appliquez. Réactivez le micro par clic droit sur l’icône de la zone de notification si nécessaire.
2. Rouvrez Audio et cliquez sur **Calibrer pendant 8 s**. Attendez l’affichage du score. Dites « OK Ava » à votre distance habituelle. Pendant la mesure, le détecteur traite les trames sans lancer de dictée ni d’action. Le score maximal combine stabilité ou confiance du décodeur. Il ne représente pas une probabilité étalonnée.
3. Répétez dans le silence puis avec les bruits habituels sans dire la formule. Choisissez un seuil supérieur aux scores des bruits et inférieur aux scores de vos essais positifs. Augmentez par pas de 0,05 en cas de faux départs. Diminuez en cas d’oublis. Appliquez. En cas de chevauchement, utilisez le raccourci.
4. Si Ava coupe la fin des phrases, allongez le silence de fin. Si elle reste en écoute, augmentez le seuil de bruit. Whisper travaille déjà en français.
5. Contrôlez avec « OK Ava, quelle heure est-il ? ». Vérifiez aussi des phrases proches sans commande et la présence de musique en fond. Le déclenchement seul du panneau ne prouve pas l’exécution d’une action.

## Évaluer et adapter sans entraînement

Le script suivant fabrique des extraits de parole synthétiques en mémoire et mesure seulement le premier étage. Chaque ligne indique le résultat attendu, le résultat détecté, le temps audio jusqu’au déclenchement en ms, le pic observé avant arrêt et le temps de calcul hors lecture. Les résultats varient entre exécutions. Le second script teste aussi la transcription et le routage, sans exécuter les actions.

```powershell
Set-Location D:\Ava
.\.venv\Scripts\python.exe -m scripts.wake_eval --threshold 0.60
.\.venv\Scripts\python.exe -m scripts.check_pipeline
```

Pour un jeu d’évaluation personnel facultatif, préparez hors du dépôt deux sous-dossiers `positive` et `negative`. Placez-y des WAV mono PCM signé 16 bits, idéalement à 16 kHz. Un seul essai par fichier, avec un peu de silence avant et après. Avec l’accord des locuteurs, variez distance, accent, débit, pièce et bruit. Incluez des exemples proches (« OK, merci », « comment ça va ? », « OK, à vendredi »), de la télévision et des conversations sans invocation. Réservez des sessions ou locuteurs séparés pour tester après réglage. Ne partagez pas ces fichiers.

```powershell
.\.venv\Scripts\python.exe -m scripts.wake_eval --folder D:\CorpusAva --threshold 0.75
```

Pour changer le vocabulaire, vérifiez la présence de chaque mot avec `Model.vosk_model_find_word`, adaptez la grammaire et relancez les évaluations positives et négatives. Gardez le contrôle indépendant du préfixe dans `transcript`. Un futur moteur entraîné devra fournir la même interface `reset()`, `feed(pcm)` et `last`. Cette procédure est un étalonnage et une évaluation, sans création de nouveaux poids. Ne déduisez pas un taux de faux positifs par heure à partir de quelques extraits courts.
