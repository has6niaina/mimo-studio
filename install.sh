#!/usr/bin/env bash
# Installe Mimo Studio : environnement Python, police libre si besoin, et lien du skill pour Claude Code.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

command -v python3 >/dev/null || { echo "Python 3 est requis."; exit 1; }
command -v ffmpeg  >/dev/null || { echo "ffmpeg est requis (macOS : brew install ffmpeg ; Linux : apt install ffmpeg)."; exit 1; }

echo "1/3 Environnement Python…"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

echo "2/3 Police…"
if [ -f /System/Library/Fonts/Supplemental/ChalkboardSE.ttc ] || [ -f polices/MaPolice-Regular.ttf ]; then
  echo "    police trouvée sur la machine"
else
  for w in Light Regular Bold; do
    [ -f "polices/ComicNeue-$w.ttf" ] || curl -fsSL -o "polices/ComicNeue-$w.ttf" \
      "https://github.com/google/fonts/raw/main/ofl/comicneue/ComicNeue-$w.ttf"
  done
  echo "    Comic Neue (licence OFL) téléchargée dans polices/"
fi

echo "3/3 Skill Claude Code…"
mkdir -p "$HOME/.claude/skills"
dest="$HOME/.claude/skills/mimo-studio"
if [ -e "$dest" ] && [ ! -L "$dest" ]; then
  echo "    $dest existe déjà et n'est pas un lien : je n'y touche pas."
else
  ln -sfn "$PWD" "$dest"
  echo "    lien créé : $dest -> $PWD"
fi

echo "Prêt. Dans Claude Code, demande par exemple : « fais une vidéo Mimo sur la règle des 50/30/20 »."
