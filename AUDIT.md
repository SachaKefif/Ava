# Audit du routage français

Cet audit mesure la voie rapide historique. Le [banc de généralisation](evaluation/README.md) mesure séparément les demandes confiées au modèle.

Le corpus comprend 103 formulations françaises distinctes. Chaque cas est comparé aux noms d’outils et aux arguments attendus après validation du registre. Les 103 cas passent. Sur 30 répétitions après amorçage, la médiane mesurée est de 32,30 µs et le 95e centile de 69,25 µs pour l’analyse directe et la validation. Le calcul exclut les outils, l’audio et Ollama.

La grammaire utilise des propositions complètes et des paramètres typés. Elle distingue une cible absolue (« baisse à trente ») d’une variation (« baisse de trente »). Les noms d’applications ont des variantes de transcription limitées à leur emplacement dans la phrase. Pour une demande composée reconnue, le plan d’Ollama doit concorder avec les actions attendues. Les requêtes complexes utilisent les outils natifs de Qwen. Un contrôle en amont bloque les formulations étrangères précédemment reconnues les plus courantes. Ce contrôle ne constitue pas un classificateur universel des langues.

La chaîne vocale utilise Vosk français, Whisper en mode transcription française, et Piper SIWIS. Le diagnostic distingue la transcription, la demande retenue et l’outil. Les deux débits évalués donnent le bon outil avec les bons arguments sur les neuf commandes de référence avec et sans activation vocale. Voir [les mesures](VALIDATION.md).

**Windows.** Le catalogue est rafraîchi sur échec et périodiquement. Les identifiants des applications du Store sont associés aux noms usuels même si le libellé est localisé. Pour certaines applications de bureau, App Paths et les emplacements connus complètent le catalogue. Le lancement Store utilise [IApplicationActivationManager](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-iapplicationactivationmanager-activateapplication) avec repli vers le mécanisme AppsFolder. Un PID transitoire a été observé pour Spotify, tandis que la fenêtre existante restait réduite. Ava privilégie la restauration de la fenêtre existante, vérifie la visibilité et le premier plan, et indique si Windows conserve une autre fenêtre active. Les processus Spotify et Calculatrice existaient déjà lors des essais. Un démarrage à froid de ces deux applications depuis une session vide reste à vérifier.

**Diagnostic.** Réglages → Diagnostic indique la source, les transcriptions successives, la demande retenue, la normalisation, le routage, les arguments après validation, le statut, la durée et le résultat. Cette vue conserve les 35 demandes les plus récentes en mémoire. Les contenus privés et le presse-papiers sont masqués. Le bouton Effacer le diagnostic vide cette vue. Un essai complet avec deux extraits générés et le contrôleur Qt a renvoyé l’heure locale et confirmé Spotify au premier plan. La lecture physique au haut-parleur et les actions de changement de piste ou de volume n’ont pas été effectuées pendant cet audit.

## Reproduire

Depuis PowerShell dans D:\Ava, exécuter les commandes suivantes.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m pytest -q
& $python -m scripts.intent_benchmark
& $python -m scripts.voice_audit
& $python -m scripts.voice_audit --slower
& $python -m scripts.check_routing
.\dist\Ava\Ava.exe --check
```

Le test vocal utilise uniquement des clips synthétiques, créés dans .cache si absents. L’option `--fresh` en régénère une série à vitesse réduite. Le test de routage réel ne donne à Qwen que les outils de calcul et de lecture système. Le diagnostic du binaire écrit son rapport dans `%LOCALAPPDATA%\Ava\check.json`.

Pour tester votre voix, essayez d’abord « Il est quelle heure ? » avec Parler, puis « OK Ava, il est quelle heure ? ». Comparez les lignes Whisper et Routage. Si le premier essai fonctionne et que le second ne déclenche même pas le panneau, vérifiez le périphérique et le seuil dans Réglages → Audio. Si le texte est correct mais le résultat inattendu, vérifiez le nom de l’outil et le retour Windows.
