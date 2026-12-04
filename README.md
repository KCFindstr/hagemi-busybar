# Hagemi Eyes

Animated pixel-art **Gemini-chan (Hagemi)** eyes for the [BUSY Bar](https://busy.app) (`72×16` front RGB LED matrix + `160×80` back OLED).

<p align="center">
  <img src="docs/images/showcase.gif" alt="Hagemi Eyes showcase" />
</p>

## Highlights

- **12 living pixel-art expressions** packed into a native BUSY Bar `.anim` asset (`392` frames @ `10 FPS`) with blinks, glances, sparkles, and subtle 1 px hair breeze — no expression is ever static.
- **Smooth blink-through transitions** whenever her mood changes (`half-shut → closed → half-open → new mood`).
- **Playful hardware interactions**: turn the wheel to browse moods, pat her head, or poke her to watch her react.
- **Zero-server Agent Control (Storage Mailbox)**: push expressions directly to your BUSY Bar from AI coding agents (Claude Code, Codex, Antigravity) or any script using the bar's built-in HTTP API.
- **Synced back OLED dashboard** showing the current mood, kaomoji, control mode (`AUTO` / `LOCK` / `API`), and button hints.
- **Wide firmware support**: runs on BUSY Bar firmware `1.3.1`, `1.4.1`, and `1.5.1` (default 128 KiB heap).

---

## Expressions

<p align="center">
  <img src="docs/images/expressions.gif" alt="All 12 Hagemi Eyes expressions" />
</p>

| ID | Mood | Aliases |
| --- | --- | --- |
| `idle` | Glances right/left, blinks, twinkling star hairpin | `calm`, `rest`, `default` |
| `happy` | Cheerful closed eyes with a little smile, bouncy hop & sparkles | `cheer`, `done`, `success`, `joy` |
| `thinking` | Looks off to the side and half-blinks | `think`, `deepthink`, `ponder` |
| `working` | Focused left-to-right scanning with flickering monitor glint | `work`, `coding`, `writing`, `reading`, `running`, `busy`, `focus` |
| `searching` | Wide-eyed scanning with squints and clue sparkles | `search`, `curious`, `scan` |
| `wink` | Playful wink, hop, and gold sparkle burst | `proud`, `smug`, `subagents`, `delegating` |
| `surprised` | Wide jittering eyes with flashing shock marks | `alert`, `asking`, `needs_you`, `shock` |
| `starry` | Pulsing four-point stars in both irises with hairpin flash | `excited`, `amazed`, `gift`, `refilled` |
| `pat` | Blissful closed eyes leaning into a head pat with pulsing blush | `pet`, `petted`, `love`, `bliss`, `purr` |
| `sleepy` | Heavy eyelids drifting shut and nodding off with floating `z`s | `sleep`, `sleeping`, `tired`, `yawn`, `low_quota` |
| `annoyed` | Narrowed glare with a throbbing red anger mark | `pout`, `angry`, `puffed`, `redhot`, `jealous`, `sulk` |
| `dizzy` | Spinning spiral irises, eye wobble, and sliding sweatdrop | `error`, `oops`, `confused`, `shaken` |

---

## Controls & Settings

### Physical Controls

| Control | Action | Behavior |
| --- | --- | --- |
| **Wheel** | Turn up / down | Cycle through all 12 expressions manually |
| **Wheel press (`OK`)** | Short press | **Head pat** (`pat` / `happy` / `starry`, calms her down if annoyed or sleepy) |
| **Wheel press (`OK`)** | Long press | **Playful poke** (`surprised` → `annoyed` → `dizzy`) |
| **Start** | Short press | Toggle **Auto-Idle** cycling (`AUTO ON`) vs **Locked** mood (`LOCKED`) |
| **Start** | Long press | Jump to a fresh random expression right away |
| **Back** | Short press | Exit cleanly |

### App Settings

Configurable from the BUSY Bar settings menu or web UI:

- **Emotion** (`auto` or any of the 12 expressions): start in Auto-Idle cycling or lock to a fixed expression.
- **Idle Switch (sec)** (`5–300`, default `14`): base interval between autonomous mood changes in Auto mode.
- **Show Mood Label** (default `true`): briefly show the expression label on the front display when switching.
- **Mood LED Glow** (default `false`): pulse the status LED with a matching tint when switching expressions.
- **API Poll (ms)** (`500–10000`, step `500`, default `2000`): how often to poll the Storage Mailbox for agent commands.

---

## Agent Control: Storage Mailbox Contract

You don't need to run a background server to control Hagemi Eyes from an AI agent or script. The BUSY Bar firmware (`≥ 1.4.1`, API `≥ 27.15.0`) already exposes a local HTTP Storage API, and Hagemi Eyes watches its app data folder as a mailbox.

### Endpoints

Replace `<HOST>` with your BUSY Bar address:
- **USB:** `10.0.4.20`
- **Wi-Fi:** your BUSY Bar's LAN IP (pass `-H "X-API-Token: <password>"` if a Wi-Fi API password is set)
- **Emulator:** `127.0.0.1:8640`

| Direction | HTTP Request | File Path |
| --- | --- | --- |
| **Write command** | `POST http://<HOST>/api/storage/write?path=/ext/apps_data/com.rabimimi.busybar.hagemi/command.json` | `/ext/apps_data/com.rabimimi.busybar.hagemi/command.json` |
| **Read live status** | `GET http://<HOST>/api/storage/read?path=/ext/apps_data/com.rabimimi.busybar.hagemi/status.json` | `/ext/apps_data/com.rabimimi.busybar.hagemi/status.json` |

### Command Payload (`command.json`)

Send a JSON object (or even plain text like `thinking` or `auto`):

```json
{
  "emotion": "working",
  "ttl": 30,
  "label": "CODING",
  "ts": 1733300000000
}
```

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `emotion` | `string` | Yes | Any of the 12 emotion IDs, any alias in the table above, or `"auto"` to return to autonomous idle cycling. Also accepts `mood`, `expression`, or `state`. |
| `ttl` | `number` | No | Seconds (`1–3600`) to hold this expression before automatically returning to `"auto"` mode. Also accepts `duration`. |
| `label` | `string` | No | Short ASCII HUD tag (up to 14 characters) flashed briefly on the front screen. |
| `ts` | `number` | No | Timestamp (or nonce) so writing the same emotion again is treated as a fresh command and refreshes its `ttl`. |

### Status Snapshot (`status.json`)

Whenever Hagemi's mood or mode changes, the app writes its current state back to `status.json`:

```json
{
  "app": "com.rabimimi.busybar.hagemi",
  "version": "1.0.0",
  "emotion": "working",
  "mode": "agent",
  "source": "api:storage",
  "updatedAt": 1733300000512,
  "emotions": ["idle", "happy", "thinking", "working", "searching", "wink", "surprised", "starry", "pat", "sleepy", "annoyed", "dizzy"]
}
```

### Examples

#### `curl`

```bash
# Show "working" with a "CODING" label for 30 seconds, then revert to Auto-Idle
curl -X POST \
  "http://10.0.4.20/api/storage/write?path=/ext/apps_data/com.rabimimi.busybar.hagemi/command.json" \
  -H "Content-Type: application/json" \
  -d '{"emotion":"working","ttl":30,"label":"CODING","ts":1733300000000}'

# Return to autonomous idle moods
curl -X POST \
  "http://10.0.4.20/api/storage/write?path=/ext/apps_data/com.rabimimi.busybar.hagemi/command.json" \
  -H "Content-Type: application/json" \
  -d '{"emotion":"auto"}'

# Check current state
curl "http://10.0.4.20/api/storage/read?path=/ext/apps_data/com.rabimimi.busybar.hagemi/status.json"
```

#### JavaScript / Node.js (`fetch`)

```js
const HOST = "http://10.0.4.20";
const CMD_PATH = "/ext/apps_data/com.rabimimi.busybar.hagemi/command.json";

await fetch(`${HOST}/api/storage/write?path=${encodeURIComponent(CMD_PATH)}`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ emotion: "thinking", ttl: 20, label: "THINKING", ts: Date.now() }),
});
```

#### Included CLI (`tools/hagemi-ctl.mjs`)

A zero-dependency CLI is included in `tools/hagemi-ctl.mjs` (defaults to emulator `127.0.0.1:8640`; override with `--addr` or `BUSY_BAR_ADDR`):

```bash
node tools/hagemi-ctl.mjs set coding --ttl 30 --label "CODING" --addr 10.0.4.20
node tools/hagemi-ctl.mjs auto --addr 10.0.4.20
node tools/hagemi-ctl.mjs status --addr 10.0.4.20
node tools/hagemi-ctl.mjs list
```

> **Firmware 1.3.1 note:** Firmware `1.3.1` does not expose `/api/storage`. On `1.3.1`, you can still switch moods externally by updating the `emotion` field via `PUT /api/apps/settings?app_id=com.rabimimi.busybar.hagemi`.

---

## Development

### Build & Run in BUSY Bar Emulator

```powershell
$cli = "$env:LOCALAPPDATA\busy-emulator\bin\busy-emulator.exe"
& $cli typecheck
& $cli dev --once
& $cli logs --since-run
```

### Regenerating Pixel Art Animations & Icons

Requires Python 3 + Pillow (`pip install pillow`):

```bash
python tools/generate_assets.py
```

This rebuilds `src/animations/hagemi_eyes.anim`, `src/appmeta/icon_front_8x8.png`, and `src/appmeta/icon_back_11x11.png` from the 12 key frames in `tools/art/hagemi_keys.png` via `tools/hagemi_frames.py`. To export per-loop preview GIFs, run `python tools/hagemi_frames.py <out-dir>`.

---

## License & Credits

- **Code:** [MIT License](LICENSE).
- **Character Art & Animation Assets** (`src/animations/hagemi_eyes.anim`, `src/appmeta/icon_*.png`, `tools/art/hagemi_keys.png`, `docs/images/*.gif`): [CC BY-NC-SA 4.0](https://github.com/lokicorvus/crosspet/blob/main/characters/LICENSE.md).
- **Character Design Credit:** Original Gemini-chan (Hagemi) character design by **ZipZipPipe (Bilibili)**.
- Fan-art homage; not affiliated with Google.
