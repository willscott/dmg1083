# DMG1083 ESP32-S3 driver board

A driver board definition for a DMG1083 led panel.
Based on the https://eta.st/dmg1083 / https://led.limehouselabs.org/docs/tiles/dmg1083/

- `hardware/`: the board as it was sent for fabrication (2026-11-09). It includes the KiCad project, gerbers and drill files.
- `firmware/`: PlatformIO firmware that is known to basically work on the board (ESP32-S3-WROOM-1-N8R2). Board-specific changes are in `firmware/BOARD_CHANGES.md`. The firmware is GPL-3.0 (`firmware/LICENSE`).

## Firmware quick start

    cd firmware
    cp include/secrets.h.example include/secrets.h   # optional: WiFi + OTA
    pio run -e esp32-s3-devkitc-1-n8r2-livegrid -t upload
    pio device monitor

## Notes

- `hardware/tools/route_freerouting.sh` expects `tools/freerouting/freerouting-2.5.0.jar` at the root of this repo. The jar is not committed; get it from github.com/freerouting/freerouting (v2.5.0) if you need to re-route.
- `firmware/include/secrets.h` is git-ignored.
