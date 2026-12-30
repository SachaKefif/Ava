# Micro et dictée française

## Vérifier sa voix en six secondes

1. Dans **Réglages → Audio**, vérifiez le micro choisi, le mode brut du micro intégré et la sortie. Appliquez en cas de modification.
2. Ouvrez **Réglages → Diagnostic**. Avec le réveil actif, le vumètre évolue en continu. Si le réveil est désactivé, le flux ne s’ouvre que sur demande. Le mode « Micro coupé » interdit aussi le test.
3. Cliquez sur **Tester le micro · 6 s**. Dites « Bonjour, quelle heure est-il ? » dès le début de la capture. L’agent ne reçoit pas la demande. **Réécouter** reproduit le son reçu avant amplification de dictée. Vérifiez le volume et la sourdine de la sortie Windows si vous n’entendez rien.
4. Le son reste en mémoire pour la réécoute. Fermer les réglages, effacer le diagnostic ou lancer un nouveau test retire la référence à cet extrait. Aucun fichier audio n’est créé. La transcription reste dans le diagnostic de session jusqu’à son effacement ou la fin de la session, sous réserve du filtre de confidentialité.
5. Pour une vraie demande, utilisez **Ctrl + Alt + Espace** et parlez sans attendre « OK Ava ». Le raccourci passe directement à l’enregistrement, y compris pendant une calibration. Un second appui interrompt la demande.

| Observation | Vérification |
|---|---|
| Flux fermé | Vérifier le choix du micro, le mode sur demande, les touches de coupure du portable et l’autorisation des applications de bureau dans Windows. |
| Pic vers 0 ou 1 en parlant | Vérifier le niveau d’entrée Windows, la position du micro et le mode de capture affiché. Comparer les deux modes avec la même phrase. Un niveau aussi bas ne permet généralement pas de restaurer les mots par amplification. |
| Barre active au repos | Le vumètre montre l’énergie acoustique, bruit compris. Seule la ligne « VAD Whisper » indique la durée conservée comme parole, marges incluses. |
| Voix audible mais 0 s conservées | Le détecteur de parole a rejeté le signal. Comparer la réécoute avec le mode brut activé puis désactivé. Vérifier la distance, le souffle et la ventilation. |
| Durée positive, transcription vide ou incorrecte | Vérifier le modèle Whisper et la fin de la phrase. Les erreurs d’initialisation et de dictée figurent dans Diagnostic. |
| Texte exact, action incorrecte | Consulter le diagnostic des outils en aval de la dictée. Le test micro n’exécute jamais d’action. |

## Chemin audio

Le choix de l’entrée reste lié à l’identifiant IMMDevice. Seul un micro reconnu comme intégré est éligible au mode brut automatique. Un micro Bluetooth exige son propre consentement. En cas d’échec d’ouverture brute, Ava essaie le mode standard sur le même identifiant et affiche le repli. Aucun basculement vers l’entrée par défaut. La sortie conserve son propre réglage.

Le flux WASAPI partagé demande à Windows du PCM signé 16 bits mono à 16 kHz. Windows effectue la conversion de fréquence et de canaux. Ava libère chaque paquet après copie, assemble des trames de 1 280 échantillons, traite les paquets silencieux comme des zéros et divise une seule fois par 32 768. Le [mode RAW de Microsoft](https://learn.microsoft.com/en-us/windows/win32/api/audioclient/ne-audioclient-audclnt_streamoptions) contourne les traitements facultatifs du flux. Des traitements permanents du matériel ou du pilote peuvent rester actifs. Aucun paramètre audio système n’est modifié.

Dans ce mode, un filtre passe-haut à 100 Hz atténue les vibrations graves et conserve son état entre trames. Le seuil énergétique s’adapte au bruit de fond. La calibration, le réveil, la dictée et le test reçoivent le même signal. L’activation manuelle conserve jusqu’à 240 ms avant le raccourci si le flux était déjà ouvert. Le test de 6 s commence sans pré-enregistrement. Pour la dictée normale, la durée maximale et le silence final sont configurables. Sans énergie significative, la capture se termine vers 5,04 s ou à la limite réglée si elle est plus courte.

Avant Whisper, Ava vérifie les valeurs flottantes mono et applique un gain plafonné à ×16 aux signaux faibles, en préservant la marge avant saturation. Le silence numérique et le bruit de quantification très faible ne sont pas amplifiés. Le filtrage de parole de Faster Whisper reste actif. Les mesures de pic et RMS sont exprimées en unités PCM16 avant ce gain. Le pic en dBFS est relatif au maximum numérique.

## Mesures du 30 décembre 2026

Micro intégré « Réseau de microphones (Realtek(R) Audio) », actif, volume d’entrée au maximum, deux canaux à 48 kHz vus par SoundDevice. Les sorties Windows étaient coupées. Aucun changement de volume. Sur 44 s de capture simultanée, l’ancien WASAPI a donné 704 000 échantillons, pic 12, RMS 1,08. Les deux canaux SoundDevice ont donné chacun 2 113 440 échantillons, pic 11,41, RMS 0,96. Aucune parole reconnue. Une autre mesure simultanée de 6 s en float32 à 16 kHz a donné un pic de 11,44 en mode standard et de 1 092,01 en brut avant filtrage. L’écart apparaît déjà au niveau du flux Windows, avant la conversion Python. Cela ne permet pas d’attribuer l’atténuation à un effet spécifique ni d’établir qu’une personne parlait pendant ces captures.

Nouvelle comparaison sur environ douze secondes, après filtrage du mode brut. Les horloges des flux sont indépendantes.

| Source à 16 kHz | Échantillons | Pic | RMS | Parole retenue |
|---|---:|---:|---:|---:|
| WASAPI standard | 192 000 | 10,00 | 0,89 | 0 s |
| SoundDevice WASAPI ramené de 48 à 16 kHz | 191 840 | 9,14 | 0,74 | 0 s |
| WASAPI brut filtré | 192 000 | 455,67 | 118,26 | 0 s |

Les deux canaux natifs SoundDevice avaient chacun 575 520 échantillons, un pic de 9,23 et un RMS de 0,74. Le gain de niveau dans le flux brut inclut du bruit ambiant. Il ne suffit pas à démontrer une meilleure intelligibilité.

Le test de l’interface avec le Realtek a reçu 96 000 échantillons en six secondes. Whisper a produit une entrée dans le diagnostic sans appel de l’agent. La réécoute s’est achevée sans erreur avec la sortie en sourdine. La qualité audible et la stéréo Bluetooth n’ont pas été contrôlées.

Indépendamment du micro, un extrait de lecture humaine de [Boule de suif](https://archive.org/details/bouledesuif_0904_librivox), partie 2, a donné la même transcription à son niveau normal et après atténuation à un pic PCM de 15. Whisper Small a conservé respectivement 3,45 s et 3,53 s. Lors d’un essai supplémentaire au pic de 10, le texte du livre a été perdu. Sur une phrase synthétique au même pic, le gain a permis de reconnaître la question de l’heure. Ces essais injectés en mémoire ne mesurent pas la reconnaissance de la voix de l’utilisateur au micro.

## Vérification de l’exécutable

Le 30 décembre, le test embarqué a ouvert le micro intégré en mode brut. Il a transmis 88 320 échantillons, soit 5,52 s à 16 kHz, avec un pic de 916,47 et un RMS de 128,30. Le traitement Whisper Small sur CPU a pris 3,17 s. Le détecteur a conservé 0 s, la transcription était vide et le flux a été fermé. La reconnaissance de la voix de l’utilisateur au micro reste à valider. Le test a envoyé WM_HOTKEY directement à la fenêtre d’Ava, sans appui physique sur le clavier.

Le diagnostic général de l’exécutable a réussi les contrôles d’interface et de texte. Avec ses réglages de diagnostic par défaut, dont Whisper Base, deux activations synthétiques ont réussi. La commande Spotify a été transcrite correctement, la question de l’heure est devenue « Quelle aurait-il ? ». L’installation conserve Whisper Small et Qwen2.5 7B. Aucun casque Bluetooth n’était connecté lors de cette passe. Les 127 tests automatisés sont passés.

## Reproduire depuis D:\Ava

Le test de l’exécutable envoie le message Windows du raccourci à sa propre fenêtre de test, détection de réveil désactivée. Il respecte la coupure du micro et utilise une base temporaire. Il consigne des mesures et le nombre de mots, sans écrire la transcription.

    Start-Process -FilePath '.\dist\Ava\Ava.exe' -ArgumentList '--check-mic' -WindowStyle Hidden -Wait
    Get-Content "$env:LOCALAPPDATA\Ava\mic-check.json"

La comparaison en parallèle vérifie que le micro intégré a une seule correspondance par nom sur WASAPI. Attendez l’invite avant de parler. La phrase attendue sert uniquement à évaluer la dictée après transcription.

    .\.venv\Scripts\python.exe -m scripts.compare_mics --seconds 8 --phrase "Bonjour, quelle heure est-il ?"
    .\.venv\Scripts\python.exe -m pytest -q
