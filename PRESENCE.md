# La sphère d’Ava

Ava démarre à la connexion Windows. Pour une relance manuelle, utilisez `D:\Ava\Ava.lnk`. Après démarrage, seule son icône reste dans la zone de notification. Pour voir la sphère sans activer le microphone, utilisez `D:\Ava\Apercu Ava.lnk`. Ce raccourci exécute le même programme avec l’option `--preview` et se ferme automatiquement après l’aperçu.

## Sur le bureau

La sphère apparaît en bas à droite de la zone disponible du moniteur, en laissant de la place à la barre des tâches. Le diamètre nominal est de 168 pixels logiques. La déformation fait légèrement varier sa silhouette. La surface transparente est plus grande que le diamètre pour préserver le mouvement. Les réglages de taille et d’écran sont disponibles par clic droit sur l’icône, puis **Réglages → Présence**.

La sphère ne reçoit pas les clics. L’application qui se trouve dessous continue de recevoir les actions de la souris. Avec **Ctrl + Alt + Espace**, vous pouvez commencer ou interrompre une demande. Un clic sur l’icône ouvre la saisie au clavier. Le bouton × et Échap la masquent. Le menu contextuel reste accessible pour couper le micro, annuler, libérer les modèles ou quitter.

Lorsqu’une opération exige une autorisation, la boîte de confirmation reste volontairement interactive. Le lancement d’un logiciel ou le basculement de fenêtre à votre demande peut changer la fenêtre active. Ces comportements sont distincts de l’affichage de la sphère.

## Fonctionnement

- `ava/desktop/glass.py` dessine une surface 3D déformée en temps réel avec un programme GLSL 3.30. Le tracé de rayons évalue la forme, sa normale, la réfraction, des reflets, des couches internes mobiles et un bord irisé. Aucune texture du bureau, capture d’écran ou séquence vidéo n’est nécessaire.
- `ava/desktop/presence.py` pilote les transitions et la fenêtre transparente. Qt compose les pixels avec alpha prémultiplié. Un rendu vectoriel animé prend le relais si le contexte OpenGL devient indisponible.
- L’écoute module le mouvement selon l’intensité du microphone. Pendant la synthèse Piper, les niveaux proviennent du signal joué. Les autres états utilisent des variations de vitesse, de forme et de teinte. SAPI utilise l’animation de parole sans niveau sonore individuel.
- Les transitions reposent sur une horloge monotone. Le rendu s’arrête en veille. Le contexte graphique est libéré après 20 secondes d’inactivité, ou 1,5 seconde en profil Économie. Ce profil demande une image toutes les 33 ms au lieu de 16 ms.
- Le texte, les réglages, l’historique, les routines, la mémoire et le diagnostic restent dans des vues distinctes accessibles à la demande. Les services de l’agent et les outils Windows restent inchangés.

## Vérifications sur ce PC

Le test de fenêtre active a identifié la GeForce RTX 4060 Laptop GPU. Les styles Windows vérifiés comprennent la transparence, le passage des clics, le maintien au premier plan, la non-activation et le mode fenêtre d’outil. Le coin des images a un alpha nul. La fenêtre active avant et après le test Win32 est restée la même aux deux échelles.

| Configuration | Zone disponible Qt | Surface de la sphère | Cadence du minuteur actif |
|---|---|---|---:|
| Échelle native | 1 920 × 1 032 | 214 × 214 à (1 698, 810) | 62,2 Hz |
| Échelle Qt forcée à 150 % | 1 280 × 688 | 214 × 214 à (1 058, 466) | 59,6 Hz |

Le rythme du minuteur mesure les mises à jour de la fenêtre, sans mesurer directement les images présentées par le compositeur Windows. Les deux tests ont confirmé que la fenêtre et son minuteur sont inactifs après la disparition. Un seul moniteur physique était disponible. Les autres positions de bureau, y compris les coordonnées négatives et le dégagement de la barre des tâches, ont été contrôlées par des tests de géométrie. Le branchement à chaud et le déplacement entre plusieurs moniteurs physiques restent à tester.

Les 283 tests couvrent les fonctions précédentes et les vérifications supplémentaires de positionnement, transparence, cycle de vie, aperçu, palette et rendu de secours. Pour refaire la vérification visuelle avec la fenêtre réelle depuis D:\Ava, exécutez les commandes suivantes.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.presence_check
.\dist\Ava\Ava.exe --preview
```

Le script de vérification ne lit pas le micro. Il enregistre dans `.cache` uniquement le contenu de la fenêtre de la sphère et ses mesures, sans capturer les autres applications.
