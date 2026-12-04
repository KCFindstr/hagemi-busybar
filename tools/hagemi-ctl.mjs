#!/usr/bin/env node
/**
 * Hagemi Eyes — Storage Mailbox CLI
 *
 * Zero-dependency helper for AI agents (Antigravity, Claude Code, Codex, scripts, etc.)
 * to control Hagemi Eyes on a BUSY Bar (USB 10.0.4.20 / Wi-Fi) or BUSY Bar Emulator (127.0.0.1:8640)
 * via the on-device Storage Mailbox.
 *
 * Usage:
 *   node tools/hagemi-ctl.mjs set thinking [--ttl 30] [--label "CODING"] [--addr 127.0.0.1:8640]
 *   node tools/hagemi-ctl.mjs auto [--addr 127.0.0.1:8640]
 *   node tools/hagemi-ctl.mjs status [--addr 127.0.0.1:8640]
 *   node tools/hagemi-ctl.mjs list
 *
 * Environment variables:
 *   BUSY_BAR_ADDR     Target host:port (default: 127.0.0.1:8640; USB BUSY Bar is 10.0.4.20)
 *   BUSY_BAR_PASSWORD Optional Wi-Fi HTTP API password (sent as X-API-Token if configured)
 */

const APP_ID = "com.rabimimi.busybar.hagemi";
const CMD_PATH = `/ext/apps_data/js_apps/${APP_ID}/command.json`;
const STATUS_PATH = `/ext/apps_data/js_apps/${APP_ID}/status.json`;

const EMOTIONS = [
  "idle",
  "happy",
  "thinking",
  "working",
  "searching",
  "wink",
  "surprised",
  "starry",
  "pat",
  "sleepy",
  "annoyed",
  "dizzy",
];

function parseArgs(argv) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg.startsWith("--")) {
      const key = arg.slice(2);
      const next = argv[i + 1];
      if (next !== undefined && !next.startsWith("--")) {
        flags[key] = next;
        i += 1;
      } else {
        flags[key] = true;
      }
    } else {
      positional.push(arg);
    }
  }
  return { positional, flags };
}

function resolveBaseUrl(addrFlag) {
  const raw = String(addrFlag || process.env.BUSY_BAR_ADDR || "127.0.0.1:8640").trim();
  if (raw.startsWith("http://") || raw.startsWith("https://")) {
    return raw.replace(/\/+$/, "");
  }
  return `http://${raw.replace(/\/+$/, "")}`;
}

function buildHeaders(contentType) {
  const headers = {};
  if (contentType) headers["Content-Type"] = contentType;
  if (process.env.BUSY_BAR_PASSWORD) {
    headers["X-API-Token"] = process.env.BUSY_BAR_PASSWORD;
  }
  return headers;
}

async function sendCommand(baseUrl, payload) {
  const url = `${baseUrl}/api/storage/write?path=${encodeURIComponent(CMD_PATH)}`;
  const body = JSON.stringify({ ...payload, ts: Date.now() });
  const res = await fetch(url, {
    method: "POST",
    headers: buildHeaders("application/json"),
    body,
  });
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`BUSY Bar returned ${res.status}: ${text}`);
  }
  return { ok: true, target: baseUrl, sent: JSON.parse(body), response: text };
}

async function readStatus(baseUrl) {
  const url = `${baseUrl}/api/storage/read?path=${encodeURIComponent(STATUS_PATH)}`;
  const res = await fetch(url, { headers: buildHeaders() });
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`BUSY Bar returned ${res.status}: ${text}`);
  }
  return JSON.parse(text);
}

async function run() {
  const { positional, flags } = parseArgs(process.argv.slice(2));
  const [cmd, arg1] = positional;
  const baseUrl = resolveBaseUrl(flags.addr);

  if (!cmd || cmd === "help" || flags.help) {
    console.log(
      [
        "Hagemi Eyes Storage Mailbox Controller",
        "",
        "Commands:",
        "  set <emotion> [--ttl <sec>] [--label <text>] [--addr <host:port>]",
        "  auto [--addr <host:port>]",
        "  status [--addr <host:port>]",
        "  list",
        "",
        `Emotions: ${EMOTIONS.join(", ")} (plus aliases: coding, done, error, love, tired, pout, proud, ...)`,
      ].join("\n"),
    );
    return;
  }

  if (cmd === "list") {
    console.log(JSON.stringify({ emotions: EMOTIONS }));
    return;
  }

  if (cmd === "set") {
    if (!arg1) {
      throw new Error("Missing emotion name. Example: node tools/hagemi-ctl.mjs set thinking --ttl 30");
    }
    const payload = { emotion: arg1 };
    if (flags.ttl !== undefined) {
      const ttl = Number(flags.ttl);
      if (Number.isFinite(ttl) && ttl > 0) payload.ttl = ttl;
    }
    if (typeof flags.label === "string" && flags.label.trim().length > 0) {
      payload.label = flags.label.trim();
    }
    const result = await sendCommand(baseUrl, payload);
    console.log(JSON.stringify(result));
    return;
  }

  if (cmd === "auto") {
    const result = await sendCommand(baseUrl, { emotion: "auto" });
    console.log(JSON.stringify(result));
    return;
  }

  if (cmd === "status") {
    const status = await readStatus(baseUrl);
    console.log(JSON.stringify(status));
    return;
  }

  throw new Error(`Unknown command "${cmd}". Run with --help for usage.`);
}

run().catch((err) => {
  console.error(JSON.stringify({ ok: false, error: err instanceof Error ? err.message : String(err) }));
  process.exitCode = 1;
});
