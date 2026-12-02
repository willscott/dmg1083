#!/bin/sh
# Build and flash over WiFi via the firmware's /update endpoint.
# Usage: ./flash-wifi.sh [host]   (default dmg1083.local; PIO=path/to/pio to override)
set -e
HOST=${1:-dmg1083.local}
PIO=${PIO:-pio}
cd "$(dirname "$0")"
"$PIO" run -e esp32-s3-devkitc-1-n8r2-livegrid
curl -sS -m 180 -F "fw=@.pio/build/esp32-s3-devkitc-1-n8r2-livegrid/firmware.bin" "http://$HOST/update"
