# Mimo Studio

Des vidéos bonhomme verticales (9:16) pour TikTok, Reels et Shorts, **gratuites et faites sur ta machine** :
voix française, sous-titres qui suivent la voix mot à mot, bruitages, caméra et 4 thèmes.

Mimo Studio est à la fois :
- un **skill Claude Code** : tu écris « fais une vidéo Mimo sur… », Claude écrit le script et le storyboard, te les montre, puis fabrique la vidéo ;
- un **outil en ligne de commande** : un fichier `scene.json` → un MP4 1080×1920.

## Thèmes

| thème | rendu |
|---|---|
| `a2` (défaut) | pop couleur, 7 décors au choix par scène : montagne, ville, bureau, chambre, plage, nuit, studio |
| `a1` | bonhomme blanc sur fond noir, mot prononcé surligné en jaune |
| `b1` | trait minimaliste sur papier blanc, accent rouge |
| `a3` | caverne : paroi texturée, feu de camp, homme des cavernes |

Le même `scene.json` peut sortir dans n'importe quel thème (`--style b1`).

## Installation

Il faut Python 3.9 ou plus récent et ffmpeg (`brew install ffmpeg` sur Mac).

```bash
./install.sh
```

Le script crée `.venv`, installe les paquets, télécharge une police libre si ta machine n'a pas Chalkboard SE, et relie le dossier à `~/.claude/skills/mimo-studio` pour que Claude Code trouve le skill.

## Utilisation

Avec Claude Code : « Fais une vidéo Mimo de 40 secondes sur l'intérêt composé ».

À la main :

```bash
mkdir -p projets/mon-sujet && cp exemples/regle-1-pourcent/scene.json projets/mon-sujet/
.venv/bin/python -m studio projets/mon-sujet/scene.json --planche   # vérifier
.venv/bin/python -m studio projets/mon-sujet/scene.json             # rendre
```

Le format complet est dans [MODE-EMPLOI.md](MODE-EMPLOI.md).

## Organisation

| dossier | contenu |
|---|---|
| `studio/` | le moteur : dessin, personnage, poses, objets, thèmes, voix, montage |
| `exemples/` | deux vidéos prêtes à rendre |
| `projets/` | tes vidéos (non suivies par git) |
| `sons/` | bruitages Kenney (CC0) |
| `polices/` | ta police éventuelle (`MaPolice-Light/Regular/Bold.ttf`) |

## À savoir

- La voix Edge TTS est gratuite mais passe par un service Microsoft non officiel. Il peut changer ou s'arrêter. Pour une chaîne monétisée, garde une voix de secours.
- Les vidéos que tu fabriques t'appartiennent.

## Licence

Code sous licence MIT (voir [LICENSE](LICENSE)). Sons, police et outils tiers : voir [CREDITS.md](CREDITS.md).
