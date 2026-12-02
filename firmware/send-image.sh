#!/bin/sh
# Show an image on the tile over WiFi.
# Usage: ./send-image.sh image.png [host] [fill|fit|stretch]
#   fill    = scale to cover 78x78 and crop the overflow (default)
#   fit     = scale to fit inside 78x78, black letterbox
#   stretch = ignore aspect ratio
# Needs ImageMagick (brew install imagemagick). Any format ImageMagick reads works.
set -e
IMG=${1:?usage: $0 image [host] [fill|fit|stretch]}
HOST=${2:-dmg1083.local}
case "${3:-fill}" in
  fill)    GEOM="78x78^" ;;
  fit)     GEOM="78x78" ;;
  stretch) GEOM="78x78!" ;;
  *) echo "mode must be fill, fit or stretch" >&2; exit 1 ;;
esac
magick "$IMG[0]" -auto-orient -background black -alpha remove -resize "$GEOM" \
  -gravity center -extent 78x78 -depth 8 rgb:- |
  curl -sS -m 20 -H "Content-Type: application/octet-stream" --data-binary @- "http://$HOST/image"
