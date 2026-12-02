# Firmware for the DMG1083 driver board v0.12

This is a copy of `esp32s3_gdma_lcd_gspi2_dma_platformio` from github.com/mrcodetastic/ESP32S3-MBI5153-DMG1075-DMA, taken at commit cc4eb22 (2026-11-08). The LIVEGRID GPIO map is unchanged.

The board-specific changes are all in `src/main.cpp`:
- GPIO9 (/OE on the 74HCT245s) is held high at boot. It goes low only while TILE_PG (GPIO12) is high, so the board never drives data into an unpowered tile.
- The status LED on GPIO11 is on while the tile is powered and the level shifters are enabled.
- VBUS is read on GPIO8 (ADC value x 11) and printed every 5 s, along with the tile power state.
- At startup the firmware waits up to 5 s for TILE_PG, so the test pattern (X, then red, green, blue) is visible.

Build and flash (PlatformIO):
    pio run -e esp32-s3-devkitc-1-n8r2-livegrid -t upload
    pio device monitor
