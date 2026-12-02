/******************************************************************************************
 * DMG1083 driver board v0.12 - test / bring-up firmware.
 * Based on the upstream demo (github.com/mrcodetastic/ESP32S3-MBI5153-DMG1075-DMA).
 *
 * Adds: tile power gating (GPIO9 /OE vs TILE_PG on GPIO12), VBUS sense (GPIO8), status LED
 * (GPIO11), WiFi + mDNS (dmg1083.local) + OTA, and a test-pattern command interpreter
 * reachable over HTTP (/cmd?c=...), a small web page (/), and USB serial.
 * Images: POST raw 78x78 RGB888 to /image (the web page and send-image.sh do this).
 * Type "help" for the command list.
 ******************************************************************************************/

#include <Matrix.h>
#include <array>
#include <esp_system.h>
#include <esp_timer.h>
#include <WiFi.h>
#include <WebServer.h>
#include <ESPmDNS.h>
#include <ArduinoOTA.h>
#include <Update.h>
#include <stdarg.h>

#if __has_include("secrets.h")
#include "secrets.h"
#endif
#ifndef WIFI_SSID
#define WIFI_SSID ""
#define WIFI_PASSWORD ""
#endif
#ifndef OTA_PASSWORD
#define OTA_PASSWORD ""
#endif

static const char *HOSTNAME = "dmg1083";

Matrix matrix;
WebServer server(80);

// ---- board pins ------------------------------------------------------------------------
static constexpr int PIN_BUF_OE  = 9;   // /OE of the 74HCT245s, 10k pull-up
static constexpr int PIN_TILE_PG = 12;  // TPS56A37 power-good, 100k to 3V3
static constexpr int PIN_VBUS    = 8;   // VBUS / 11
static constexpr int PIN_LED     = 11;  // status LED, active high
static bool buffersOn = false;
static bool forceOff = false;           // "oe off" command, or during OTA

// ---- log ring buffer (served at /log) -------------------------------------------------
static char logBuf[6144];
static size_t logHead = 0;
static bool logWrapped = false;

static void logf(const char *fmt, ...) {
  char line[256];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(line, sizeof line - 2, fmt, ap);
  va_end(ap);
  if (n < 0) return;
  if (n > (int)sizeof line - 3) n = sizeof line - 3;
  char stamp[16];
  int sn = snprintf(stamp, sizeof stamp, "[%7lu] ", (unsigned long)millis());
  Serial.print(stamp);
  Serial.println(line);
  auto put = [](const char *s, int len) {
    for (int i = 0; i < len; i++) {
      logBuf[logHead++] = s[i];
      if (logHead == sizeof logBuf) { logHead = 0; logWrapped = true; }
    }
  };
  put(stamp, sn);
  put(line, n);
  put("\n", 1);
}

static String logText() {
  String s;
  if (logWrapped) s.concat(logBuf + logHead, sizeof logBuf - logHead);
  s.concat(logBuf, logHead);
  return s;
}

static uint32_t vbusMilliVolts() { return analogReadMilliVolts(PIN_VBUS) * 11; }

static void updatePowerGate() {
  const bool pg = digitalRead(PIN_TILE_PG) == HIGH;
  const bool want = pg && !forceOff;
  if (want != buffersOn) {
    buffersOn = want;
    digitalWrite(PIN_BUF_OE, want ? LOW : HIGH);
    digitalWrite(PIN_LED, want ? HIGH : LOW);
    logf("tile power %s, VBUS %.2f V -> level shifters %s", pg ? "GOOD" : "OFF",
         vbusMilliVolts() / 1000.0, want ? "ENABLED" : "disabled");
    if (want) {
      // The MBI5153 config sent in matrix.start() never reaches the tile while the 245s are off
      // (or the tile is unpowered), so (re)send it every time the outputs come on.
      delay(20);
      matrix.mbi().configurePanel();
      logf("MBI config sent: reg1=0x%04X reg2=0x%04X", matrix.mbi().lastCfg1, matrix.mbi().lastCfg2);
    }
  }
}

// ---- test-pattern state -----------------------------------------------------------------
enum Mode { M_ANIM, M_STATIC, M_RAW };
static Mode mode = M_ANIM;
static String lastCmd = "anim";
static uint8_t animBright = 255;
static bool holdFrame = false;   // "hold on": stop re-sending frames (no per-frame scan restart)

static const char *renderName() {
  switch (matrix.renderPath) {
    case Matrix::RENDER_FAST: return "fast";
    case Matrix::RENDER_REF:  return "ref";
    default:                  return "raw";
  }
}

static void setRenderPath(Matrix::RenderPath p) {
  matrix.renderPath = p;
  matrix.mbi().resetFrameBuffer();  // clear stale bits (the fast path only writes the top 8 bits)
}

static inline uint8_t c8(float v) { return v <= 0 ? 0 : v >= 255 ? 255 : (uint8_t)v; }

static void drawAnim() {
  float t = (float)((millis() % 6000) / 6000.f);
  float tt = (float)((millis() % 28000) / 28000.f);
  for (int x = 0; x < PANEL_MBI_RES_X; x++) {
    // Upstream has "* 2*PI" outside sin(), so f overshoots 255 and wraps (contour artifacts).
    float f = ((sinf((tt - (float)x / PANEL_MBI_RES_Y / 32.f) * 2.f * PI) + 1) / 2) * animBright;
    float r = max(min(cosf(2.f * PI * (t + ((float)x / PANEL_MBI_RES_Y + 0.f) / 3.f)) + 0.5f, 1.f), 0.f);
    float g = max(min(cosf(2.f * PI * (t + ((float)x / PANEL_MBI_RES_Y + 1.f) / 3.f)) + 0.5f, 1.f), 0.f);
    float b = max(min(cosf(2.f * PI * (t + ((float)x / PANEL_MBI_RES_Y + 2.f) / 3.f)) + 0.5f, 1.f), 0.f);
    for (int y = 0; y < PANEL_MBI_RES_Y; y++) {
      if (y * 2 < PANEL_MBI_RES_Y) {
        float k = (2.f * y + 1) / PANEL_MBI_RES_Y;
        matrix.drawPixel(x, y, RGB(c8(r * k * f), c8(g * k * f), c8(b * k * f)));
      } else {
        float k = (2.f * (PANEL_MBI_RES_Y - y) - 1) / PANEL_MBI_RES_Y;
        matrix.drawPixel(x, y, RGB(c8((r * k + 1 - k) * f), c8((g * k + 1 - k) * f), c8((b * k + 1 - k) * f)));
      }
    }
  }
}

static const char *HELP =
    "Commands (x,y = logical pixel 0-77; colour r g b 0-255, default white):\n"
    "  help | status | log\n"
    "  anim [bright]          upstream rainbow demo (default 255)\n"
    "  off                    all black\n"
    "  fill r g b             solid colour\n"
    "  pixel x y [r g b]      one pixel\n"
    "  row y [r g b]          one horizontal line\n"
    "  col x [r g b]          one vertical line\n"
    "  x [r g b]              both diagonals (upstream startup X)\n"
    "  border [r g b]         1-px frame around the panel\n"
    "  corners                5x5 blocks: TL red, TR green, BL blue, BR white\n"
    "  bands                  rows 0-19 red, 20-39 green, 40-59 blue, 60-77 white;\n"
    "                         alternate 16-px chip columns at half brightness\n"
    "  ramp                   static brightness ramp 0..255 left to right, per band colour\n"
    "  freeze                 draw the current animation frame and keep it static\n"
    "  grid n [r g b]         lines every n pixels\n"
    "  raw g s c ch [r g b]   one LED by HARDWARE address, bypassing x/y mapping:\n"
    "                         g=lane group 0-3, s=scan 0-19, c=chip 0-4, ch=channel 0-15;\n"
    "                         -1 = all (e.g. 'raw 0 5 -1 -1' = scan line 5 of group 0)\n"
    "  render fast|ref        pick frame renderer (fast = upstream transpose, ref = reference)\n"
    "  ladder                 each row y lights a bar of length 3*(y%20)+2 (scan-line ID)\n"
    "  hold on|off            stop/resume sending frames (tests per-frame resync)\n"
    "  cfg1 hex | cfg2 hex    resend MBI config with this register value (0 = default)\n"
    "  cfg                    show current config register values\n"
    "  rotate 0|180           panel orientation (default 180: ribbon on the left)\n"
    "  oe on|off              force the level shifters off / back to automatic\n";

static String statusText() {
  char b[320];
  snprintf(b, sizeof b,
           "mode: %s\nrender: %s, rotate %d\ntile power: %s, level shifters %s%s\nVBUS: %.2f V\n"
           "wifi: %s  ip %s  rssi %d\nuptime: %lu s, free heap %u\n",
           lastCmd.c_str(), renderName(), matrix.rotate180 ? 180 : 0, digitalRead(PIN_TILE_PG) ? "good" : "off",
           buffersOn ? "on" : "off", forceOff ? " (forced off)" : "", vbusMilliVolts() / 1000.0,
           WiFi.isConnected() ? "connected" : "not connected", WiFi.localIP().toString().c_str(),
           WiFi.isConnected() ? WiFi.RSSI() : 0, (unsigned long)(millis() / 1000),
           (unsigned)ESP.getFreeHeap());
  return String(b);
}

// Parse up to n ints; returns how many were read.
static int ints(const char *s, int *v, int n) {
  int k = 0;
  while (k < n && *s) {
    char *end;
    long x = strtol(s, &end, 10);
    if (end == s) break;
    v[k++] = (int)x;
    s = end;
  }
  return k;
}

static String runCommand(String line) {
  line.trim();
  if (line.isEmpty()) return "";
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  cmd.toLowerCase();
  const char *args = sp < 0 ? "" : line.c_str() + sp + 1;
  int v[8];
  int n = ints(args, v, 8);
  auto col = [&](int start, uint8_t &r, uint8_t &g, uint8_t &b) {
    r = g = b = 255;
    if (n >= start + 3) { r = v[start]; g = v[start + 1]; b = v[start + 2]; }
  };
  uint8_t r, g, b;

  if (cmd == "help") return HELP;
  if (cmd == "status") return statusText();
  if (cmd == "log") return logText();

  if (cmd == "render") {
    String a = String(args); a.trim();
    if (a == "fast") setRenderPath(Matrix::RENDER_FAST);
    else if (a == "ref") setRenderPath(Matrix::RENDER_REF);
    else return "usage: render fast|ref\n";
    logf("render -> %s", renderName());
    return String("render ") + renderName() + "\n";
  }
  if (cmd == "rotate") {
    String a = String(args); a.trim();
    if (a == "0") matrix.rotate180 = false;
    else if (a == "180") matrix.rotate180 = true;
    else return "usage: rotate 0|180\n";
    if (mode == M_STATIC) return "rotation set; re-send the pattern\n";
    return "ok\n";
  }
  if (cmd == "hold") {
    String a = String(args); a.trim();
    holdFrame = (a == "on");
    if (holdFrame) matrix.update();  // make sure the current image is in the chips
    logf("hold %s", holdFrame ? "on" : "off");
    return holdFrame ? "frames held (no more updates)\n" : "frames resumed\n";
  }
  if (cmd == "cfg1" || cmd == "cfg2") {
    String a = String(args); a.trim();
    if (a.isEmpty()) return "usage: cfg1 <hex> (0 = default)\n";
    uint16_t val = (uint16_t)strtoul(a.c_str(), nullptr, 16);
    if (cmd == "cfg1") matrix.mbi().cfg1Override = val; else matrix.mbi().cfg2Override = val;
    matrix.mbi().configurePanel();
    char b[96];
    snprintf(b, sizeof b, "config sent: reg1=0x%04X reg2=0x%04X\n", matrix.mbi().lastCfg1, matrix.mbi().lastCfg2);
    logf("%s", b);
    return b;
  }
  if (cmd == "cfg") {
    char b[96];
    snprintf(b, sizeof b, "reg1=0x%04X reg2=0x%04X (overrides 0x%04X 0x%04X)\n", matrix.mbi().lastCfg1,
             matrix.mbi().lastCfg2, matrix.mbi().cfg1Override, matrix.mbi().cfg2Override);
    return b;
  }
  if (cmd == "oe") {
    String a = String(args); a.trim();
    forceOff = (a == "off");
    updatePowerGate();
    return forceOff ? "level shifters forced off\n" : "level shifters follow tile power\n";
  }

  // --- patterns ---
  if (cmd == "raw") {
    if (n < 4) return "usage: raw g s c ch [r g b]   (-1 = all)\n";
    col(4, r, g, b);
    if (matrix.renderPath != Matrix::RENDER_RAW) setRenderPath(Matrix::RENDER_RAW);
    matrix.mbi().resetFrameBuffer();
    int count = 0;
    for (int gg = 0; gg < 4; gg++)
      for (int ss = 0; ss < PANEL_SCAN_LINES; ss++)
        for (int cc = 0; cc < PANEL_MBI_CHAIN_LEN; cc++)
          for (int ch = 0; ch < PANEL_MBI_LED_CHANS; ch++) {
            if ((v[0] >= 0 && v[0] != gg) || (v[1] >= 0 && v[1] != ss) ||
                (v[2] >= 0 && v[2] != cc) || (v[3] >= 0 && v[3] != ch)) continue;
            matrix.mbi().setRaw(gg, ss, cc, ch, r * 257, g * 257, b * 257);
            count++;
          }
    mode = M_RAW;
    lastCmd = line;
    logf("cmd: %s (%d LEDs)", line.c_str(), count);
    return String("ok: ") + count + " LEDs\n";
  }

  // Everything below draws into the logical framebuffer; leave raw mode if we were in it.
  if (matrix.renderPath == Matrix::RENDER_RAW) setRenderPath(Matrix::RENDER_FAST);
  const int W = PANEL_PHY_RES_X, H = PANEL_PHY_RES_Y;

  if (cmd == "anim") {
    animBright = n >= 1 ? constrain(v[0], 0, 255) : 255;
    mode = M_ANIM;
  } else {
    matrix.fillScreen(RGB(0, 0, 0));
    if (cmd == "off") {
    } else if (cmd == "fill") {
      col(0, r, g, b); matrix.fillScreen(RGB(r, g, b));
    } else if (cmd == "pixel") {
      if (n < 2) return "usage: pixel x y [r g b]\n";
      col(2, r, g, b); matrix.drawPixel(v[0], v[1], RGB(r, g, b));
    } else if (cmd == "row") {
      if (n < 1) return "usage: row y [r g b]\n";
      col(1, r, g, b); matrix.drawFastHLine(0, v[0], W, RGB(r, g, b));
    } else if (cmd == "col") {
      if (n < 1) return "usage: col x [r g b]\n";
      col(1, r, g, b); matrix.drawFastVLine(v[0], 0, H, RGB(r, g, b));
    } else if (cmd == "x") {
      col(0, r, g, b);
      matrix.drawLine(0, 0, W - 1, H - 1, RGB(r, g, b));
      matrix.drawLine(W - 1, 0, 0, H - 1, RGB(r, g, b));
    } else if (cmd == "border") {
      col(0, r, g, b); matrix.drawRect(0, 0, W, H, RGB(r, g, b));
    } else if (cmd == "corners") {
      matrix.fillRect(0, 0, 5, 5, RGB(255, 0, 0));
      matrix.fillRect(W - 5, 0, 5, 5, RGB(0, 255, 0));
      matrix.fillRect(0, H - 5, 5, 5, RGB(0, 0, 255));
      matrix.fillRect(W - 5, H - 5, 5, 5, RGB(255, 255, 255));
    } else if (cmd == "bands") {
      const RGB c[4] = {RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255), RGB(255, 255, 255)};
      for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
          RGB k = c[min(y / PANEL_SCAN_LINES, 3)];
          if (((x + 2) / PANEL_MBI_LED_CHANS) & 1) k = RGB(k.r / 6, k.g / 6, k.b / 6);
          matrix.drawPixel(x, y, k);
        }
    } else if (cmd == "ladder") {
      const RGB c[4] = {RGB(255, 0, 0), RGB(0, 255, 0), RGB(0, 0, 255), RGB(255, 255, 255)};
      for (int y = 0; y < H; y++)
        matrix.drawFastHLine(0, y, 3 * (y % PANEL_SCAN_LINES) + 2, c[min(y / PANEL_SCAN_LINES, 3)]);
    } else if (cmd == "ramp") {
      // each 20-row band: brightness 0..255 left to right, in red / green / blue / white
      for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
          uint8_t v = (uint8_t)(x * 255 / (W - 1));
          int band = min(y / PANEL_SCAN_LINES, 3);
          matrix.drawPixel(x, y, RGB(band == 0 || band == 3 ? v : 0, band == 1 || band == 3 ? v : 0,
                                     band == 2 || band == 3 ? v : 0));
        }
    } else if (cmd == "freeze") {
      drawAnim();  // one frame of the animation, then keep it static
    } else if (cmd == "grid") {
      if (n < 1 || v[0] < 2) return "usage: grid n [r g b]\n";
      col(1, r, g, b);
      for (int k = 0; k < W; k += v[0]) matrix.drawFastVLine(k, 0, H, RGB(r, g, b));
      for (int k = 0; k < H; k += v[0]) matrix.drawFastHLine(0, k, W, RGB(r, g, b));
    } else {
      return "unknown command (try help)\n";
    }
    mode = M_STATIC;
  }
  lastCmd = line;
  logf("cmd: %s", line.c_str());
  return "ok\n";
}

// ---- image upload ----------------------------------------------------------------------
// POST /image with a raw body of exactly 78*78*3 bytes: RGB888, row-major, top-left first.
// The web page at / converts any browser-decodable image to this; send-image.sh does the
// same from the command line with ImageMagick.
static constexpr size_t IMG_BYTES = (size_t)PANEL_PHY_RES_X * PANEL_PHY_RES_Y * 3;
static uint8_t imgBuf[IMG_BYTES];
static size_t imgLen = 0;
static bool imgOverflow = false;

static void imageUploadChunk() {
  HTTPRaw &raw = server.raw();
  if (raw.status == RAW_START) {
    imgLen = 0;
    imgOverflow = false;
  } else if (raw.status == RAW_WRITE) {
    if (imgLen + raw.currentSize > IMG_BYTES) {
      imgOverflow = true;
    } else {
      memcpy(imgBuf + imgLen, raw.buf, raw.currentSize);
      imgLen += raw.currentSize;
    }
  } else if (raw.status == RAW_ABORTED) {
    imgLen = 0;
  }
}

static void imageUploadDone() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  if (!server.hasRaw() || imgOverflow || imgLen != IMG_BYTES) {
    char b[128];
    snprintf(b, sizeof b, "expected %u bytes of raw RGB888 (%dx%d), got %u%s\n", (unsigned)IMG_BYTES,
             PANEL_PHY_RES_X, PANEL_PHY_RES_Y, (unsigned)imgLen, imgOverflow ? "+" : "");
    server.send(400, "text/plain", b);
    return;
  }
  if (matrix.renderPath == Matrix::RENDER_RAW) setRenderPath(Matrix::RENDER_FAST);
  const uint8_t *p = imgBuf;
  for (int y = 0; y < PANEL_PHY_RES_Y; y++)
    for (int x = 0; x < PANEL_PHY_RES_X; x++, p += 3) matrix.drawPixel(x, y, RGB(p[0], p[1], p[2]));
  mode = M_STATIC;
  lastCmd = "image";
  logf("image uploaded (%u bytes)", (unsigned)imgLen);
  server.send(200, "text/plain", "ok\n");
}

// ---- web page ---------------------------------------------------------------------------
static const char PAGE[] PROGMEM = R"HTML(<!doctype html><meta name=viewport content="width=device-width">
<title>DMG1083</title><style>body{font:15px system-ui;margin:16px;max-width:640px}
button{margin:3px;padding:8px 10px}input{width:70%;padding:8px}pre{background:#eee;padding:8px;white-space:pre-wrap}</style>
<h3>DMG1083 test</h3>
<form onsubmit="go(c.value);return false"><input id=c placeholder="command, e.g. row 5"><button>Send</button></form>
<div id=b></div>
<h4>Image</h4><input type=file id=f accept="image/*" style="width:auto">
<select id=fit><option value=cover>fill (crop)<option value=contain>fit (letterbox)<option value=fill>stretch</select>
<button onclick=up()>Upload</button><br><canvas id=cv width=78 height=78
style="width:234px;height:234px;image-rendering:pixelated;background:#000;margin-top:6px"></canvas>
<pre id=o></pre><pre id=s></pre>
<script>
const q=["anim","off","x","corners","bands","border","grid 10","fill 255 0 0","fill 0 255 0","fill 0 0 255",
"render fast","render ref","raw -1 0 -1 -1","raw 0 -1 0 0","help"];
for(const k of q){const e=document.createElement('button');e.textContent=k;e.onclick=()=>go(k);b.append(e)}
async function go(k){o.textContent=await (await fetch('/cmd?c='+encodeURIComponent(k))).text();st()}
async function st(){s.textContent=await (await fetch('/cmd?c=status')).text()}
async function draw(){const fl=f.files[0];if(!fl)return null;const im=await createImageBitmap(fl);
const W=78,c=cv.getContext('2d'),m=fit.value;c.fillStyle='#000';c.fillRect(0,0,W,W);
let dw=W,dh=W;if(m!='fill'){const s=(m=='cover'?Math.max:Math.min)(W/im.width,W/im.height);dw=im.width*s;dh=im.height*s}
c.imageSmoothingQuality='high';c.drawImage(im,(W-dw)/2,(W-dh)/2,dw,dh);return c}
f.onchange=fit.onchange=draw;
async function up(){const c=await draw();if(!c){o.textContent='pick an image first';return}
const d=c.getImageData(0,0,78,78).data,rgb=new Uint8Array(78*78*3);
for(let i=0,j=0;i<d.length;i+=4){const a=d[i+3]/255;rgb[j++]=d[i]*a;rgb[j++]=d[i+1]*a;rgb[j++]=d[i+2]*a}
const r=await fetch('/image',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:rgb});
o.textContent=await r.text();st()}
st();setInterval(st,3000);
</script>)HTML";

static void setupNetwork() {
  if (strlen(WIFI_SSID) == 0) {
    logf("wifi: no credentials (create include/secrets.h) - USB serial only");
    return;
  }
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(HOSTNAME);
  WiFi.setSleep(false);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  logf("wifi: connecting to %s", WIFI_SSID);

  server.on("/", [] { server.send_P(200, "text/html", PAGE); });
  server.on("/cmd", [] {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.send(200, "text/plain", runCommand(server.arg("c")));
  });
  server.on("/log", [] { server.send(200, "text/plain", logText()); });
  // Image upload: raw RGB888 body, see imageUploadDone().
  server.on("/image", HTTP_POST, imageUploadDone, imageUploadChunk);

  // Firmware upload over HTTP:  curl -F "fw=@firmware.bin" http://dmg1083.local/update
  // Stops the display DMA first so flash writes don't fight it.
  server.on("/update", HTTP_POST,
    [] {
      const bool ok = !Update.hasError();
      server.send(200, "text/plain", ok ? "update OK, rebooting\n" : "update FAILED\n");
      logf("HTTP update %s", ok ? "OK - rebooting" : "FAILED");
      delay(300);
      ESP.restart();
    },
    [] {
      HTTPUpload &up = server.upload();
      if (up.status == UPLOAD_FILE_START) {
        forceOff = true;
        updatePowerGate();
        holdFrame = true;
        spi_transfer_loop_stop();
        logf("HTTP update: receiving %s", up.filename.c_str());
        if (!Update.begin(UPDATE_SIZE_UNKNOWN)) logf("Update.begin failed: %s", Update.errorString());
      } else if (up.status == UPLOAD_FILE_WRITE) {
        if (Update.write(up.buf, up.currentSize) != up.currentSize) logf("Update.write failed: %s", Update.errorString());
      } else if (up.status == UPLOAD_FILE_END) {
        if (Update.end(true)) logf("HTTP update: %u bytes written", (unsigned)up.totalSize);
        else logf("Update.end failed: %s", Update.errorString());
      }
    });

  ArduinoOTA.setHostname(HOSTNAME);
  if (strlen(OTA_PASSWORD)) ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.onStart([] {
    forceOff = true;  // blank the tile while flash writes stall the DMA
    updatePowerGate();
    holdFrame = true;
    spi_transfer_loop_stop();
    logf("OTA: update starting");
  });
  ArduinoOTA.onError([](ota_error_t e) {
    logf("OTA: error %d", (int)e);
    forceOff = false;
  });
}

static void networkLoop() {
  static bool up = false;
  if (strlen(WIFI_SSID) == 0) return;
  if (WiFi.isConnected() && !up) {
    up = true;
    MDNS.begin(HOSTNAME);
    MDNS.addService("http", "tcp", 80);
    server.begin();
    ArduinoOTA.begin();
    logf("wifi: connected, ip %s (http://%s.local/)", WiFi.localIP().toString().c_str(), HOSTNAME);
  } else if (!WiFi.isConnected() && up) {
    up = false;
    logf("wifi: disconnected, retrying");
  }
  if (up) {
    server.handleClient();
    ArduinoOTA.handle();
  }
}

static void serialLoop() {
  static String buf;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (buf.length()) Serial.print(runCommand(buf));
      buf = "";
    } else if (buf.length() < 120) {
      buf += c;
    }
  }
}

// ---- setup / loop -----------------------------------------------------------------------
void setup(void) {
  pinMode(PIN_BUF_OE, OUTPUT);
  digitalWrite(PIN_BUF_OE, HIGH);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);
  pinMode(PIN_TILE_PG, INPUT);
  analogSetPinAttenuation(PIN_VBUS, ADC_11db);

  Serial.begin(115200);
  delay(200);
  logf("DMG1083 test firmware, built " __DATE__ " " __TIME__);

  matrix.start();
  delay(100);

  setupNetwork();

  for (int i = 0; i < 50 && digitalRead(PIN_TILE_PG) != HIGH; i++) delay(100);
  updatePowerGate();
  logf("type 'help' (serial or http://%s.local/)", HOSTNAME);
}

void loop() {
  updatePowerGate();
  networkLoop();
  serialLoop();

  if (mode == M_ANIM) drawAnim();
  if (!holdFrame) matrix.update();

  static uint32_t lastReport = 0;
  if (millis() - lastReport > 30000) {
    lastReport = millis();
    logf("VBUS %.2f V, tile power %s, mode '%s', render %s", vbusMilliVolts() / 1000.0,
         digitalRead(PIN_TILE_PG) ? "good" : "off", lastCmd.c_str(), renderName());
  }
}
