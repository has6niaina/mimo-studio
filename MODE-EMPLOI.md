# Mimo Studio – mode d'emploi (thèmes A1, B1, A2, A3)

Une vidéo = un dossier dans `projets/` avec un fichier `scene.json`. Tout est gratuit et local.

## Thèmes

Le même `scene.json` peut sortir dans 4 styles :

| thème | rendu |
|---|---|
| `a1` | noir & blanc : bonhomme blanc sur fond noir, mot prononcé surligné en jaune |
| `b1` | trait minimaliste : papier blanc, encre noire, rouge en accent, grosse tête expressive, sous-titres gris discrets |
| `a2` | pop couleur : ciel dégradé avec rayons de soleil, montagnes, falaise ; bonhomme avec bonnet rouge et t-shirt jaune |
| `a3` | caverne : paroi texturée, stalactites, feu de camp animé, entrée de grotte ; homme des cavernes en tunique léopard |

Le thème par défaut du studio est **A2** (fichier `config.json`). Pour un autre thème : `"style": "b1"` dans le fichier de la vidéo, ou `--style b1` au moment du rendu.
Une sortie dans un autre thème que celui du fichier prend le suffixe du thème (`ma-video-b1.mp4`).

### Décors A2

En A2, chaque scène peut avoir son décor : ajoute `"decor": "bureau"` à côté de `"debut"`.

| décor | ce qu'on voit |
|---|---|
| `montagne` (défaut) | ciel et rayons de soleil, montagnes, falaise herbeuse |
| `ville` | immeubles avec fenêtres allumées, trottoir et route |
| `bureau` | mur beige, grande fenêtre sur la ville, tableau, étagère de livres, parquet |
| `chambre` | murs bleu pastel, poster, fenêtre, lit, tapis |
| `plage` | soleil, mer avec vagues, palmier, sable |
| `nuit` | ciel étoilé, lune, collines ; les traits deviennent clairs |
| `studio` | fond chaud uni, idéal pour les graphiques et les chiffres |

Les autres thèmes ignorent `decor`, donc le même fichier marche partout.

## Faire une vidéo

1. Copie `exemples/regle-1-pourcent/` vers `projets/mon-sujet/` et modifie son `scene.json`.
2. Fais une planche (une image par seconde) pour vérifier rapidement :
   `.venv/bin/python -m studio projets/mon-sujet/scene.json --planche` → `review/planche-a2.jpg`
3. Pour vérifier une seule image : `... --image 4.2`
4. Lance le rendu final : `.venv/bin/python -m studio projets/mon-sujet/scene.json [--style b1]` → MP4 1080×1920.

Si le texte ne change pas, la voix n'est pas régénérée. Les sous-titres se découpent tout seuls et surlignent le mot prononcé.

## Le fichier scene.json

```json
{
  "texte": "Le texte lu par la voix.",
  "voix": "fr-FR-HenriNeural",          // ou fr-FR-DeniseNeural, fr-FR-VivienneMultilingualNeural…
  "debit": "+0%",                        // "+10%" plus rapide
  "sortie": "ma-video.mp4",
  "style": "a2",                         // facultatif : a1, b1, a2 ou a3 (défaut : a2)
  "musique": {"fichier": "musique.mp3", "volume": 0.12},   // facultatif
  "sous_titres": {"y": 1470, "taille": 52, "surligne": true},
  "scenes": [ { "debut": "mot", "sol": 1250, "camera": {...}, "acteurs": {...}, "objets": {...}, "actions": [...] } ]
}
```

**Moments (`debut`, `a`)** : `"jour"` = le premier « jour » prononcé *dans cette scène*.
Variantes : `"jour#2"` (le 2e), `"jour+0.3"` (0,3 s après), `"fin:jour"` (fin du mot), `"fin"` (fin de la voix), ou un nombre de secondes.

**Coordonnées** : l'écran fait 1080 × 1920, x vers la droite, y vers le bas. Le sol est à y = 1250 par défaut.

## Acteurs (bonhommes)

`"mimo": {"x": 380, "sens": 1, "pose": "neutre", "taille": 150, "sol": 1250, "cache": false}`

| fait | paramètres |
|---|---|
| `walk` / `run` | `vers` (x) ou `chemin` (nom d'un graphique, d'une montagne ou d'un trait), `duree` |
| `pose` | `pose`, `duree`, `tenir` (revient à la pose d'avant après n secondes) |
| `hop` / `jump` | `vers` [x, sol], `hauteur`, `duree` |
| `reach` | `cible` [x, y] ou nom d'objet, `bras` 1/2, `tenir` |
| `wave`, `talk`, `shake` | `duree` |
| `face` | `sens` 1 / -1 |
| `look` | `valeur` (-1 bas … 1 haut) |
| `show` / `hide` | — |

Poses : neutre, content, triste, fatigue, haussement, reflechit, montre, montre_haut, victoire, pousse, porte,
mains_hanches, facepalm, surpris, peur, accroupi, assis, saut, salut.
Pour une pose sur mesure : `{"base": "triste", "a1": 1.2, "mouth": 0.5}`.

## Objets

`"g": {"type": "graphique", "x": 200, "y": 1250, ...paramètres}`

Types : texte, bulle, fleche, cercle, piece, coeur, ampoule, nuage, horloge, telephone, porte, drapeau,
montagne, escalier, graphique (forme exp / decroit / ligne), coche, croix, etoile, soleil, arbre, maison,
billet, batterie, cible, sol, trait (points libres).
Couleurs : ink (blanc), dim (gris), accent (jaune), red, green. Ajoute `"devant": true` pour qu'un objet passe devant les bonhommes.

| fait | paramètres |
|---|---|
| `appear` | se dessine au trait, `duree` |
| `pop` | apparaît avec un rebond (son auto) |
| `drop` | tombe du haut (son auto) |
| `move` | `vers` [x, y], `arc`, `angle` |
| `rotate`, `scale` | `angle` / `echelle` |
| `shake`, `vanish`, `erase` | — |
| `count` | `de`, `jusqua`, `format` ("x{:.0f}") : nombre qui défile |
| `text`, `color` | `texte` / `couleur` |
| `attach` / `detach` | `acteur`, `membre` (hand1, hand2, head…), `decalage` : l'objet suit la main |

Chaque action accepte aussi `"son": "fichier.ogg"`, `"volume"`, `"son_a"` (0 = au début, 1 = à la fin), ou `"son": "aucun"`.

## Caméra

Dans la scène : `"camera": {"zoom": 1.25, "centre": [430, 1000]}`.
En action : `{"a": "mot", "qui": "camera", "fait": "zoom", "zoom": 1.1, "centre": [600, 920], "duree": 0.6}`, ou `"fait": "shake"`.

## À savoir

- Les bruitages sont dans `sons/` : le pack « Interface Sounds » de Kenney (CC0, domaine public). Tu peux y ajouter tes propres `.ogg`.
- Police : sur Mac, Chalkboard SE (police du système, jamais copiée dans le projet) ; ailleurs, Comic Neue (licence libre OFL), téléchargée par `install.sh`. Pour ta propre police, mets `MaPolice-Light.ttf`, `MaPolice-Regular.ttf` et `MaPolice-Bold.ttf` dans `polices/`.
- Le signe « × » n'existe pas dans ces polices : écris « x ».
- La voix Edge TTS est gratuite mais passe par un service Microsoft non officiel : il peut changer ou s'arrêter sans prévenir.
