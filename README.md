# Ava pour Windows 11

Voir [les essais de musique, applications et jeux](VALIDATION.md), [l’architecture et l’audit](AUDIT.md), [les essais de réalisation d’objectifs](evaluation/README.md) et [la validation vocale](WAKE_WORD.md). Les diagnostics de session sont accessibles depuis la zone de notification.

Assistant vocal personnel en français. L’activation, la reconnaissance vocale, la synthèse, le stockage et l’agent fonctionnent sur le PC. Les recherches web et Spotify ouvrent les applications correspondantes et peuvent nécessiter Internet.

## Démarrer

Sur ce PC, Ava démarre automatiquement à l’ouverture de votre session Windows. Pour relancer Ava après avoir choisi **Quitter**, double-cliquez sur **D:\Ava\dist\Ava\Ava.exe**. Le raccourci **D:\Ava\Ava.lnk** pointe vers le même programme. Conservez le sous-dossier `_internal` à côté de l’exécutable et les modèles dans `D:\Ava\models`. Le premier démarrage peut prendre quelques secondes. Ollama reste indépendant. Le modèle utilisé par défaut est `qwen2.5:7b`.

1. Au lancement, Ava reste invisible. Survolez son icône dans la zone de notification pour vérifier l’état. Dites « OK Ava, combien de batterie me reste-t-il ? » en une phrase ou appuyez sur **Ctrl + Alt + Espace**. Seule la sphère apparaît, puis elle disparaît après la réponse. Les demandes d’autorisation conservent leur fenêtre de confirmation.
2. Appuyez à nouveau sur **Ctrl + Alt + Espace** pour interrompre une demande active. Le clic droit sur l’icône donne accès à **Annuler**, **Couper le micro**, **Réglages**, **Libérer les modèles** et **Quitter**. Une action déjà transmise à Windows peut se terminer.
3. Un clic gauche sur l’icône ouvre la saisie au clavier avec la dernière réponse. Échap ou × la masque. L’option `--text` permet d’ouvrir cette palette au démarrage. Vous pouvez la déplacer en faisant glisser son fond.
4. Dans **Réglages → Modèle**, choisissez le modèle parmi les modèles installés d’Ollama, puis **Appliquer**. Le nom est également modifiable au clavier. Le modèle doit accepter les outils natifs et le format JSON contraint. Pour un autre port local, modifiez l’adresse, appliquez et rouvrez les réglages. La case de démarrage ajoute ou retire uniquement l’entrée Ava dans la clé Run de l’utilisateur. Elle est activée par défaut. Décochez **Lancer à la connexion Windows** pour la désactiver.
5. Dans **Réglages → Audio**, choisissez le micro, la voix et la sortie. Appliquez avant de tester les nouveaux réglages. Voir [Calibration et évaluation](WAKE_WORD.md).

   **Casque Bluetooth :** laissez « Micro intégré uniquement » pour la détection et la dictée, et « Sortie par défaut de Windows » (multimédia) ou choisissez la sortie stéréo de votre casque. Ava ouvre uniquement le point de terminaison de capture choisi, jamais le micro Windows par défaut. Les choix sont enregistrés sous forme d’identifiants stables et l’écoute attend le même micro s’il est déconnecté. Un micro Bluetooth ou dont le transport est inconnu exige une confirmation explicite, car il peut activer le mode mains libres et dégrader la musique. Dans Audio, « Couper complètement le micro » ferme le flux, tandis que désactiver seulement « OK Ava » laisse la possibilité de parler sur raccourci. Aucun réglage audio global Windows n’est modifié.
   **Diagnostic du micro** — Dans **Réglages → Diagnostic**, cliquez sur **Tester le micro · 6 s** et dites une phrase sans « OK Ava ». Le vumètre montre le flux actif. Le journal indique le nombre d’échantillons, le gain de dictée, la durée retenue par le détecteur de parole et le texte de Whisper. **Réécouter** restitue la capture avant ce gain. Aucune commande ne peut partir de ce test. [Comprendre les mesures et comparer les modes](MICROPHONE.md).

6. Dans **Réglages → Accès**, vérifiez les dossiers locaux autorisés et les favoris. La première configuration propose les dossiers personnels existants Documents, Bureau, Téléchargements, Images et Musique. Ajoutez un dossier de projet précis pour l’utiliser dans une routine. Un changement s’applique à tous les descendants du dossier.

## Présence à l’écran

**Réglages → Présence** permet de choisir le diamètre de la sphère (168 px par défaut, de 96 à 300 px logiques) et l’écran souhaité. Le mode « Écran du pointeur » choisit le moniteur à l’activation et conserve la position pendant la demande. L’écran principal sert de repli si un écran choisi est débranché. Essayez **Afficher la sphère pendant 4 s** pour voir les réglages avant de les appliquer.

Pour un aperçu indépendant sans démarrer le micro ou l’agent, double-cliquez sur **D:\Ava\Apercu Ava.lnk** ou exécutez `.\dist\Ava\Ava.exe --preview`. Le rendu est calculé en direct avec le même moteur que pendant l’écoute.

La sphère de verre réagit au niveau sonore pendant l’écoute et la synthèse Piper. Le mouvement et les reflets évoluent lors de la transcription, de la réflexion et de l’exécution. Une teinte rosée signale une erreur. Consultez Diagnostic si nécessaire. Les clics traversent la sphère et la fenêtre active conserve le clavier.

Voir [le moteur de rendu et ses vérifications](PRESENCE.md).

## Agent Windows

Toute demande libre en français passe par Qwen, y compris les demandes qui font référence à une routine enregistrée. Seul le bouton **Tester** lance directement les étapes que vous venez de valider dans l’éditeur de routines. Ollama doit être disponible, même pour l’heure. Les modèles doivent accepter les outils natifs et les réponses JSON contraintes. Ava choisit les capacités natives en priorité. Pour une opération simple, le résultat de l’outil suffit. L’inspection graphique reste disponible quand une fonction native ne couvre pas l’objectif. Répondez à une demande de précision au clavier ou dites de nouveau « OK Ava ». Le contexte de précision reste disponible deux minutes.

Dans **Réglages → Diagnostic**, suivez les appels proposés, les arguments validés, les observations et les tentatives de correction. Une étape peut échouer même si les autres ont réussi. L’agent s’arrête en cas de refus, de délai dépassé ou de répétition sans progrès. Les effets déjà transmis à Windows restent possibles après annulation.

Pour une interaction graphique, laissez la fenêtre visible. Ava demande l’autorisation d’inspecter ses contrôles accessibles, puis une seconde autorisation décrivant le contrôle et l’action. Vérifiez le nom du processus, la fenêtre et le libellé. Selon le contrôle, Ava peut invoquer, basculer, sélectionner, déplier ou replier un menu ou une liste, cliquer au centre ou envoyer une flèche ciblée. Les titres et libellés proviennent des applications et peuvent être trompeurs. Refusez en cas de doute. Aucun accès libre au clavier, aux coordonnées, au shell ou au code.

Ava peut aussi écrire dans un champ Windows accessible après confirmation du champ et du texte. Par défaut, elle ajoute du texte à la fin. Le remplacement nécessite une demande et une confirmation. Les champs masqués, les fenêtres protégées et les navigateurs sont exclus de la saisie. Dans un champ de texte Win32 compatible, Ava peut sélectionner tout le texte ou placer le curseur au début ou à la fin. Elle vérifie la sélection sans envoyer de touches globales ni lire le presse-papiers.

Voir [le bilan des essais sur Windows](VALIDATION.md) et [le protocole de généralisation](evaluation/README.md).

## Musique, applications et jeux

Le contrôle musical passe par les sessions multimédias Windows. Ava résout le lecteur au moment de la commande. Après une commande réussie, Ava privilégie ce même lecteur pendant une minute si aucun autre lecteur n’est demandé. Cela évite de changer de lecteur après une pause. Si deux sessions correspondent au même nom, précisez le lecteur. Les commandes de lecture et les changements de piste sont vérifiés par relecture du statut et des métadonnées.

Les applications et les jeux sont cherchés dans le catalogue Windows. Ava utilise les identifiants du Store et les exécutables locaux enregistrés par Windows, y compris les raccourcis dont le chemin utilise un identifiant de dossier système. Un groupe de mots du titre est accepté s’il ne correspond qu’à une entrée. Le modèle ne fournit ni chemin exécutable ni arguments de lancement. Ouvrir un lanceur ne garantit pas que le jeu est démarré. Une fermeture envoie une demande de fermeture normale à la fenêtre que vous avez confirmée. Ava ne tue pas le processus. Un jeu peut demander de sauvegarder ou refuser la fermeture.

## Navigateur et onglets

Demandez par exemple « Bascule sur l’onglet Documentation puis lis le texte de la page » ou « Suis le lien Tarifs de la page active ». Ava utilise l’accessibilité Windows dans les fenêtres de navigateur déjà ouvertes. La commande d’ouverture d’une adresse ou d’une recherche utilise le navigateur par défaut. Windows confirme uniquement la transmission de cette commande.

- Pour créer un onglet vide, laissez le navigateur souhaité au premier plan ou indiquez son nom si une seule fenêtre correspond. Ava utilise le bouton natif de la barre d’onglets. Elle vérifie que le nombre d’onglets a augmenté et que le nouvel onglet est actif. Cette opération ordinaire ne demande pas de confirmation.
- Laissez la fenêtre visible et non réduite. Donnez un titre unique, même partiel. Si plusieurs fenêtres sont ouvertes, sélectionnez d’abord un onglet. La sélection est vérifiée dans la barre des onglets. Windows peut conserver une autre fenêtre au premier plan.
- Ava demande confirmation pour lire des titres ou du contenu privé, fermer un onglet ou activer un lien. Le texte est limité à 12 fragments visibles et 16 liens. Un lien doit être unique, encore présent dans la même page et pointer vers une adresse HTTP ou HTTPS. Après activation, Ava compare la destination observée à l’adresse annoncée. Redirections et ouvertures dans un autre onglet peuvent rester non confirmées.
- La lecture dépend des informations exposées par le navigateur. Si la page est inaccessible, remettez-la au premier plan et attendez la fin du chargement. Les pages internes, champs de saisie, cadres imbriqués et formulaires complexes ne sont pas pris en charge par cet outil. Aucun port de débogage, accès aux cookies, profil supplémentaire ou extension requis.
- Chrome a été testé sur des pages locales. Edge, Opera, Brave, Firefox et Vivaldi sont détectés mais leur prise en charge dépend de leurs contrôles accessibles et reste à vérifier.

## Gmail et Google Agenda

Ces services sont facultatifs. Sans compte relié, les outils correspondants ne sont pas proposés au modèle et aucun appel Google n’est nécessaire. Une fois connecté, vérifiez toujours le compte et l’action dans la confirmation.

1. Dans la [console Google Cloud](https://console.cloud.google.com/), créez ou sélectionnez un projet personnel. Activez Gmail API et/ou Google Calendar API. Configurez l’écran de consentement et ajoutez votre compte parmi les utilisateurs de test si nécessaire.
2. Créez un [client OAuth pour application de bureau](https://developers.google.com/identity/protocols/oauth2/native-app). Téléchargez son fichier JSON dans un emplacement privé hors du dépôt. Ne le partagez pas.
3. Dans **Réglages → Services**, cliquez sur **Connecter** à côté du service, choisissez ce fichier et terminez l’autorisation dans votre navigateur sous 150 secondes. Répétez pour le second service si souhaité. Le changement s’applique immédiatement.
4. **Déconnecter** retire les identifiants de ce service sur ce PC. Pour révoquer également l’accès côté Google, ouvrez [les connexions de votre compte](https://myaccount.google.com/connections). Si Google expire l’autorisation, déconnectez puis reconnectez le service.

Le flux OAuth utilise PKCE et une adresse temporaire sur 127.0.0.1. Le compte est identifié par son adresse vérifiée. Le Gestionnaire d’identifiants Windows conserve le client et le jeton de renouvellement dans la session utilisateur. Les jetons ne sont pas fournis au modèle. Les extraits et événements autorisés peuvent être traités par le modèle local pendant la demande. Les résultats privés se lisent dans la palette, accessible par clic sur l’icône d’Ava.

- [Gmail](https://developers.google.com/workspace/gmail/api/auth/scopes) utilise `gmail.readonly` et `gmail.compose`. Recherche et extraits de cinq messages maximum, création d’un brouillon ou envoi en texte simple à un destinataire. Vérifiez le destinataire, l’objet et le corps du message avant de confirmer. L’acceptation par Gmail ne garantit pas la livraison.
- [Google Agenda](https://developers.google.com/workspace/calendar/api/auth) utilise `calendar.events.owned`. Consultation des dix premiers événements sur 1 à 31 jours et ajout d’un rendez-vous sans invité dans l’agenda principal, selon l’heure locale du PC. Vérifiez les dates proposées avant de valider.
- Exemple combiné à essayer après connexion — « Retrouve le dernier mail concernant mon cours, puis ajoute le créneau annoncé à mon agenda pour une heure. » Si l’extrait est incomplet, précisez le jour et l’heure. Les actions externes nécessitent un accord ponctuel. En cas de réponse réseau incertaine, vérifiez le compte avant de recommencer.

## Objectifs à essayer

La disponibilité des capacités et les décisions du modèle déterminent le résultat. Quand Ava demande confirmation, vérifiez la cible avant d’accepter.

| Demande | Effet attendu |
|---|---|
| Ouvre Visual Studio Code et la calculatrice | Deux demandes de lancement auprès de Windows |
| Ouvre Spotify, baisse le volume à 30 % et lance Visual Studio Code | Trois objectifs locaux, vérifiés séparément |
| Piste suivante / reprends la musique / coupe le son | Contrôle de la session ou du volume |
| Baisse la luminosité | Réduction de 10 points sur le premier écran compatible |
| Quelle musique est en cours ? | Métadonnées de la session multimédia Windows |
| Cherche Daft Punk sur Spotify | Recherche uniquement |
| Ouvre fifa.fr et quow.fr | Ouverture par le navigateur par défaut |
| Trouve mon dernier CV | Recherche du nom « cv » par date de modification |
| Ouvre mon dernier CV | Recherche, affichage du chemin, confirmation avant ouverture |
| Rappelle-moi de travailler dans 30 minutes | Rappel persistant |
| Lance un minuteur de 3 minutes / mets une alarme à 20h | Échéance locale |
| Souviens-toi que je préfère les réponses courtes | Ajout explicite dans SQLite |
| Que sais-tu de moi ? / oublie cette information | Consultation / suppression du dernier souvenir après confirmation |
| Calcule 9 * (12 + 7) | Analyse arithmétique restreinte |
| Quel est mon GPU ? | Modèle et mémoire vidéo si disponibles |

Ava utilise uniquement le français. Le détecteur Vosk fonctionne localement. La dictée Whisper est fixée au français et ne démarre qu’après activation. La voix locale est celle de Piper SIWIS ou une voix française Windows.

## Installer depuis les sources

Sur Windows x64, avec Python 3.11, le lanceur `py`, curl et Ollama déjà installé, exécutez depuis PowerShell les commandes suivantes. Le premier téléchargement des dépendances et des modèles vocaux nécessite Internet.

```powershell
Set-Location D:\Ava
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\launch.ps1
```

Le script vérifie le Python cible, simule la résolution, installe les versions verrouillées de `requirements.txt` dans `.venv` via uv ou pip, vérifie les dépendances, récupère les ressources vocales et lance les tests. Il ne modifie ni Ollama ni son répertoire de modèles. Pour une autre racine, ajoutez `-ModelRoot D:\ModelesAva -Whisper base` à setup.ps1. Pour installer une variante sans modifier la configuration, utilisez `.\.venv\Scripts\python.exe scripts\models.py --whisper small`, puis sélectionnez-la dans Audio. Les poids Whisper restent hors de l’exécutable. La transcription est toujours demandée en français.

Quittez Ava dans la zone de notification avant de reconstruire.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
.\dist\Ava\Ava.exe --check
```

PyInstaller produit une distribution en dossier, sans console, non signée. Le diagnostic utilise un stockage temporaire, exécute des lectures Windows et des essais de voix en mémoire et écrit `%LOCALAPPDATA%\Ava\check.json`. Inspectez aussi les champs de résultats et de transcription. Le mode diagnostic utilise les modèles du chemin par défaut. Il ne déclenche pas les commandes transcrites.

## Routines et mémoire

Dans **Réglages → Routines**, sélectionnez **Nouvelle routine**. L’exemple modifiable « mode travail » ouvre VS Code et quow.fr, règle le volume et crée un minuteur. La liste sous l’éditeur donne les paramètres de chaque outil. Utilisez **Enregistrer** puis dites « mode travail ». **Tester** enregistre et exécute réellement après confirmation. Chaque étape est validée de nouveau au moment de l’exécution. Les routines s’arrêtent sur échec. Pour ouvrir un projet, ajoutez une étape de ce type après avoir autorisé son dossier.

```json
{"name":"ouvrir_fichier","arguments":{"chemin":"D:\\Projets\\MonProjet"}}
```

Les souvenirs sont des faits explicites, par exemple un nom, des applications ou sites fréquents et des préférences. Les préférences récentes sont fournies au modèle comme données. Les faits ne deviennent pas des instructions exécutables. Utilisez les favoris et routines pour définir des alias d’action. Ava ne collecte pas automatiquement les habitudes. L’onglet Mémoire permet de chercher et supprimer les faits et de supprimer des rappels. Ava doit tourner pour les notifications. Les rappels échus pendant un arrêt sont repris au lancement. Les alarmes ne réveillent pas Windows.

## Données, autorisations et limites

- Réglages, rappels, faits et routines dans `%LOCALAPPDATA%\Ava` sous forme de JSON et SQLite locaux non chiffrés. L’historique des échanges et des outils est limité à la session. Le journal rotatif indique les erreurs et la réception de la première trame du micro, sans enregistrer son contenu. Les échantillons micro restent en mémoire. Les captures explicitement autorisées vont dans le sous-dossier Captures.
- Évitez les secrets. Le détecteur d’informations sensibles est heuristique. Le fonctionnement local ne nécessite aucun compte externe. Seuls les services Google facultatifs utilisent OAuth. Les requêtes d’inférence vont à l’adresse de boucle locale. Le navigateur, Spotify et les applications ouvertes ont leurs propres politiques réseau.
- Les lectures système, les commandes musicales, le volume, la luminosité, les ouvertures d’applications, les changements de taille ou de premier plan, les rappels et la création de dossiers autorisés se font sans dialogue. Ava demande confirmation pour les opérations sensibles, les fermetures, les lectures privées, les contrôles génériques et les actions externes. Une cible suggérée par des données non fiables peut aussi nécessiter une confirmation. Le consentement expire en 60 secondes. Il n’existe aucun outil de shell, d’élévation, de suppression de fichier ou d’écrasement. Les déplacements concernent les documents et médias pris en charge sur un même volume sans changement d’extension, ainsi que les dossiers vides.
- Le modèle local reçoit les statuts, certaines mesures, les noms de programmes découverts et les libellés de contrôles autorisés. Les chemins issus de recherches, les valeurs des champs éditables et le contenu du presse-papiers restent hors des observations. Les actions affichent les retours du registre. Un lancement transmis ne prouve pas qu’une application est prête. Une recherche de musique ne prouve pas qu’un morceau est en lecture.
- La lecture d’un morceau précis par son identifiant nécessiterait une intégration facultative de contrôle Spotify avec autorisation OAuth, appareil de lecture disponible et compte compatible. Elle n’est pas incluse. Aucune intégration de messagerie, d’achat ou de cloud n’est activée.

## Ressources et extension

Sur ce PC, Whisper Small fonctionne à la demande sur CPU INT8 avec filtrage vocal. Une installation neuve utilise Base par défaut. Pour changer de modèle installé, ouvrez **Réglages → Audio → Modèle Whisper**. Voir [la comparaison des dictées](VALIDATION.md). Le profil Économie réduit les fils de calcul et libère les modèles après utilisation. Performance accroît le parallélisme CPU. Le mode CUDA ne tente d’utiliser que les petites variantes quand la mémoire libre mesurée dépasse 3 500 Mio, avec retour CPU en cas d’échec et libération après dictée. Ce seuil est une précaution et ne réserve pas de VRAM. Gardez CPU pendant vos jeux. Le maintien Ollama est configurable, par exemple 5m, 0 ou -1. Libérer le modèle peut affecter d’autres clients du même serveur.

Le point de composition est `ava/runtime.py`. Chaque module de `ava/tools` fournit `install(reg)`. Le décorateur `@reg.tool()` construit le schéma Pydantic à partir des annotations et de la documentation. Ajoutez d’abord les autorisations dans `ava/permissions.py`. Réservez `parallel=True` aux lectures indépendantes et `private=True` aux résultats privés. Le protocole `Provider` de `ava/provider.py` isole l’adaptateur Ollama. L’agent est limité à douze actions par demande et à un nombre de tours configurable. Il n’y a pas de serveur Ava à démarrer.

Voir [tests et mesures](VALIDATION.md) et [dépannage](TROUBLESHOOTING.md).
