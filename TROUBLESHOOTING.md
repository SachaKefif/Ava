# Dépannage

| Symptôme | Vérification |
|---|---|
| Absente après connexion | Vérifiez **Réglages → Modèle → Lancer à la connexion Windows** et **Applications → Démarrage** dans Windows. Le programme utilise le compte courant. Il ne fonctionne pas avant la connexion ni pendant la veille du PC. |
| Aucun panneau au lancement | Ava est invisible en veille. Cliquez sur l’icône dans la zone de notification pour écrire ou faites un clic droit pour ouvrir Réglages. |
| Sphère sur un autre écran | Dans Présence, choisissez Écran principal et testez l’aperçu. Vérifiez le choix après avoir débranché un écran. |
| Animation simplifiée | Le rendu vectoriel de secours prend le relais si le pilote ne fournit pas OpenGL 3.3. Vérifiez le champ renderer du diagnostic intégré. |
| La musique Bluetooth devient mono pendant l’écoute | Choisissez le micro intégré dans Réglages → Audio et la sortie stéréo (ou multimédia Windows). Refusez le micro Bluetooth. Coupez complètement le micro pour vérifier que le flux est fermé. Si la qualité reste dégradée, une autre application peut utiliser le micro du casque. |
| Le micro ne répond pas | Dans Windows, autorisez le micro pour les applications de bureau, choisissez le bon périphérique dans Audio, appliquez puis vérifiez « Couper micro ». Si le micro est indisponible, Ava réessaie après cinq secondes. |
| Sphère visible, commande ignorée | Ouvrez [Diagnostic du microphone](MICROPHONE.md). Vérifiez le pic, le RMS et les secondes de parole dans le test de 6 s. Dans Audio, comparez le mode brut du micro intégré et le mode standard en appliquant chaque modification. |
| Raccourci inutilisable | Une autre application peut réserver Ctrl + Alt + Espace. Essayez le bouton Parler. |
| La détection se lance à tort | Voir [calibration](WAKE_WORD.md). Comparez les deux scores, augmentez le seuil acoustique ou désactivez la détection en conservant le bouton. |
| Voix absente ou incorrecte | Vérifiez la sortie Windows et le format du périphérique, le volume et les deux fichiers ONNX et JSON de la voix. Sélectionnez SAPI pour essayer les voix installées dans Windows. SAPI synthétise en mémoire et utilise la même sortie sélectionnée que Piper ; une voix Windows en français de France est nécessaire. |
| Ollama indisponible | Essayez `ollama list` et `.\.venv\Scripts\python.exe -m scripts.probe`. Vérifiez l’adresse, la présence du modèle et la prise en charge des outils. Un chargement à froid peut dépasser dix secondes. Les demandes libres nécessitent Ollama. Les routines par nom exact restent accessibles. |
| Latence ou mémoire vidéo | Choisissez le profil Économie et le CPU pour Whisper, libérez les modèles, réduisez le contexte ou la durée de maintien. En CUDA, les bibliothèques nécessaires à CTranslate2 doivent déjà être accessibles. |
| Le lecteur ne répond pas | Ouvrez la source et démarrez une première lecture. Certaines applications n’exposent pas de session [Windows Media Control](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssession). |
| Application introuvable | Utilisez son nom affiché dans le catalogue Applications Windows. Relancez Ava après installation d’un nouveau logiciel. L’activation au premier plan peut être limitée par Windows. |
| Dossier ou document refusé | Vérifiez les chemins absolus dans Accès, les types autorisés, les droits NTFS et l’existence du dossier parent. Les chemins réseau, les extensions exécutables et les remplacements sont refusés. |
| Reconstruction ou chargement en échec | Gardez le dossier _internal. Vérifiez `%LOCALAPPDATA%\Ava\ava.log`, puis relancez setup.ps1 et build.ps1. Les DLL de Windows et le pilote audio restent nécessaires. |

Les modèles sont téléchargés par `scripts/models.py`. Les fichiers Whisper et Piper sont récupérés depuis une révision du dépôt sélectionnée au moment du téléchargement, avec contrôle de taille et de SHA-256 lorsque le dépôt fournit un condensat LFS. Les archives Vosk proviennent du site du projet. Les téléchargements interrompus peuvent être relancés. Un modèle incorrect ou absent n’autorise pas d’envoi de son vers le cloud.

## Ressources vocales

- [Faster Whisper Base multilingue](https://huggingface.co/Systran/faster-whisper-base/tree/main)
- [Piper français SIWIS](https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR/siwis/medium)
- [Modèles Vosk](https://alphacephei.com/vosk/models)

Les fiches de voix sont conservées dans le dossier local voices. Consultez-les ainsi que les licences des dépendances et des modèles avant toute redistribution. Ce projet est configuré pour un usage personnel local.
