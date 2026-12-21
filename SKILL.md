---
name: mimo-studio
description: Crée des vidéos bonhomme (stick figure) verticales 9:16 pour TikTok, Reels et Shorts, entièrement gratuites et locales, avec Mimo, voix française Edge TTS, sous-titres mot à mot, bruitages et 4 thèmes (A2 pop couleur avec décors, A1 noir, B1 trait minimaliste, A3 caverne). À utiliser quand on demande une vidéo bonhomme, une vidéo stickman, une vidéo explicative courte ou une vidéo « Mimo » sur un sujet, un texte ou un script.
---

# Mimo Studio

Moteur maison qui transforme un fichier `scene.json` en MP4 1080×1920, 30 i/s, son à −16 LUFS.
Tout tourne sur la machine : dessin Python (Pillow), voix Edge TTS, montage ffmpeg.

Toutes les commandes se lancent depuis le dossier de ce skill (celui qui contient ce fichier) :

```bash
.venv/bin/python -m studio projets/<sujet>/scene.json --planche   # planche de contrôle
.venv/bin/python -m studio projets/<sujet>/scene.json --image 4.2 # une seule image
.venv/bin/python -m studio projets/<sujet>/scene.json             # rendu final
```

Si `.venv` n'existe pas, lance d'abord `./install.sh`. Sur macOS, ajoute `/opt/homebrew/bin` au `PATH` si `ffmpeg` est introuvable.

Référence complète du format (acteurs, poses, objets, actions, caméra, décors) : [MODE-EMPLOI.md](MODE-EMPLOI.md).
Deux exemples complets : [exemples/regle-1-pourcent/scene.json](exemples/regle-1-pourcent/scene.json) (A1, 21 s) et [exemples/millionnaire-30-ans/scene.json](exemples/millionnaire-30-ans/scene.json) (A2 avec un décor par scène, 41 s).

## Déroulé d'une vidéo

1. **Cadrer.** Sujet, durée (30 à 45 s par défaut), thème (celui de `config.json` sinon). Parle à l'utilisateur dans sa langue ; la vidéo est en français sauf demande contraire.
2. **Script.** Phrases courtes et parlées. Une accroche forte dans les 3 premières secondes, une idée par phrase, une fin qui appelle à l'action. Environ 2,5 mots par seconde.
3. **Storyboard.** Pour chaque scène : le mot qui la déclenche, le décor (en A2), ce que fait Mimo, les objets qui apparaissent et sur quel mot. Chaque idée parlée doit se voir à l'écran.
4. **Accord.** Montre le script et le storyboard, et attends un oui avant de rendre.
5. **Écrire `projets/<sujet>/scene.json`.** Pars d'un exemple. Accroche chaque action à un mot prononcé (`"a": "mot"`) : c'est ce qui synchronise image et voix.
6. **Planche.** Lance `--planche`, puis ouvre `projets/<sujet>/review/planche-<thème>.jpg` et regarde-la vraiment : objets qui se chevauchent, texte coupé ou caché par Mimo, action trop tôt ou trop tard, écran vide trop longtemps. Corrige et recommence. Pour un doute précis, utilise `--image T`.
7. **Rendu final**, puis vérifie :
   - `ffprobe` : 1080×1920, h264 + aac ;
   - `ffmpeg -i video.mp4 -af ebur128 -f null -` : environ −16 LUFS ;
   - une planche de la vidéo encodée (`fps=2,scale=120:-1,tile=…`) ouverte et regardée.
8. **Livrer** la vidéo, et proposer un `publication.md` (titres, description, hashtags, commentaire épinglé).

## Règles de mise en scène

- Garde les sous-titres lisibles : rien d'important sous y = 1450 (zone des boutons TikTok).
- Pas plus de 2 ou 3 objets nouveaux à la fois ; efface ou fais disparaître ce qui ne sert plus.
- Un personnage qui arrive entre par le bord de l'écran au lieu d'apparaître d'un coup.
- Le texte posé sur un objet doit tenir dessus (réduis `taille` plutôt que de déborder).
- En A2, change de décor quand l'idée change ; `studio` (fond uni) convient aux graphiques et aux chiffres.
- Polices : « × » et « → » n'existent pas ; écris « x » et dessine une `fleche`.

## Honnêteté

- Dis à l'utilisateur ce que tu as vérifié : tu vois des images fixes, tu n'as ni regardé la vidéo en vitesse réelle ni écouté le son.
- Edge TTS est gratuit mais passe par un service Microsoft non officiel : signale-le pour une chaîne monétisée.
- Ne publie jamais une vidéo à la place de l'utilisateur.
