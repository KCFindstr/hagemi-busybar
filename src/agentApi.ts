/**
 * On-device Storage Mailbox & Settings adapter for Hagemi Eyes.
 *
 * External agents or scripts push commands directly to the BUSY Bar's built-in HTTP API:
 *   1. On-device Storage Mailbox (firmware >= 1.4.1 / API >= 27.15.0):
 *        Write JSON to `/ext/apps_data/com.rabimimi.busybar.hagemi/command.json` via
 *        `POST /api/storage/write?path=/ext/apps_data/com.rabimimi.busybar.hagemi/command.json`
 *        (mapped inside the app sandbox to `/ext/data/command.json`).
 *        The app publishes live state back to `/ext/data/status.json`.
 *   2. BUSY Bar Settings API (fallback for firmware 1.3.1):
 *        Update the `emotion` setting via `PUT /api/apps/settings`.
 */

import manifest from "./appmeta/manifest.json";
import { EMOTION_IDS, resolveEmotion, type EmotionId } from "./emotions";
import { loadAppConfig, type AppConfig } from "./config";

const APP = manifest.id;
const BASE_URL = `http://${__BUSY_ADDR__}`;
const STORAGE_CMD_PATH = "/ext/data/command.json";
const STORAGE_STATUS_PATH = "/ext/data/status.json";
const SETTINGS_REFRESH_MS = 6000;

export type ControlMode = "auto" | "manual" | "agent";

export interface AgentCommand {
  /** Target emotion, or "auto" to return to autonomous idle switching. */
  readonly emotion: EmotionId | "auto";
  /** Optional time-to-live in milliseconds before automatically reverting to Auto mode. */
  readonly ttlMs?: number;
  /** Optional short ASCII status tag displayed briefly in the HUD / back screen. */
  readonly label?: string;
  /** Origin of this command. */
  readonly source: "storage" | "settings";
}

export interface AgentStatusSnapshot {
  readonly app: string;
  readonly version: string;
  readonly emotion: EmotionId;
  readonly mode: ControlMode;
  readonly source: string;
  readonly updatedAt: number;
  readonly emotions: readonly EmotionId[];
}

/** Parses a semantic version string "a.b.c" and compares against (major, minor). */
function isApiAtLeast(semver: string, minMajor: number, minMinor: number): boolean {
  const parts = semver.split(".");
  const maj = parseInt(parts[0] ?? "0", 10);
  const min = parseInt(parts[1] ?? "0", 10);
  if (!Number.isFinite(maj) || !Number.isFinite(min)) return false;
  return maj > minMajor || (maj === minMajor && min >= minMinor);
}

/** Parses raw command text (either a bare emotion name or JSON object). */
function parseCommandPayload(raw: string, source: AgentCommand["source"]): AgentCommand | null {
  const text = raw.trim();
  if (!text) return null;

  // Allow plain text like "thinking" or "auto"
  if (!text.startsWith("{")) {
    const low = text.toLowerCase();
    if (low === "auto") return { emotion: "auto", source };
    const direct = resolveEmotion(low);
    return direct ? { emotion: direct, source } : null;
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object") return null;
  const obj = parsed as Record<string, unknown>;

  const rawEmotion = obj.emotion ?? obj.mood ?? obj.expression ?? obj.state;
  let emotion: EmotionId | "auto" | null = null;
  if (typeof rawEmotion === "string" && rawEmotion.trim().toLowerCase() === "auto") {
    emotion = "auto";
  } else {
    emotion = resolveEmotion(rawEmotion);
  }
  if (!emotion) return null;

  let ttlMs: number | undefined;
  const ttlSec = typeof obj.ttl === "number" ? obj.ttl : typeof obj.duration === "number" ? obj.duration : undefined;
  if (ttlSec !== undefined && Number.isFinite(ttlSec) && ttlSec > 0) {
    ttlMs = Math.min(3600, Math.max(1, ttlSec)) * 1000;
  }

  let label: string | undefined;
  if (typeof obj.label === "string") {
    // Restrict to printable ASCII for BUSY Bar bitmap fonts
    const clean = obj.label.replace(/[^\x20-\x7E]/g, "").trim().slice(0, 14);
    if (clean.length > 0) label = clean;
  }

  return { emotion, ttlMs, label, source };
}

export class AgentBridge {
  private storageSupported = false;
  private lastStorageRaw = "";
  private lastSettingsEmotion: "auto" | EmotionId = "auto";
  private checkInFlight = false;
  private statusInFlight = false;
  private lastSettingsCheckAt = 0;

  /** Detects firmware capabilities (storage sandbox requires API >= 27.15.0 / fw 1.4.1+). */
  async init(initialConfig: AppConfig): Promise<void> {
    this.lastSettingsEmotion = initialConfig.emotionSetting;
    this.lastSettingsCheckAt = Date.now();
    try {
      const res = await fetch(`${BASE_URL}/api/version`);
      if (res.ok) {
        const body = (await res.json()) as { api_semver?: unknown };
        if (typeof body.api_semver === "string") {
          this.storageSupported = isApiAtLeast(body.api_semver, 27, 15);
        }
      }
    } catch {
      this.storageSupported = false;
    }

    if (this.storageSupported) {
      await this.ensureCommandMailbox();
    }
  }

  /**
   * Ensures `/ext/data/command.json` exists so polling never triggers 400 Bad Request logs,
   * while preserving any command written before the app started.
   */
  private async ensureCommandMailbox(): Promise<void> {
    try {
      const listUrl = `${BASE_URL}/api/storage/list?path=${encodeURIComponent("/ext/data")}`;
      const res = await fetch(listUrl);
      if (res.ok) {
        const body = (await res.json()) as { list?: Array<{ name?: string }> };
        const hasCmd =
          Array.isArray(body.list) && body.list.some((entry) => entry?.name === "command.json");
        if (hasCmd) return;
      }
      const writeUrl = `${BASE_URL}/api/storage/write?path=${encodeURIComponent(STORAGE_CMD_PATH)}`;
      await fetch(writeUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      this.lastStorageRaw = "{}";
    } catch {
      // Best-effort initialization; polling will continue safely.
    }
  }

  isStorageSupported(): boolean {
    return this.storageSupported;
  }

  /** Publishes the current state to `/ext/data/status.json` so external agents can inspect it. */
  async publishStatus(snapshot: AgentStatusSnapshot): Promise<void> {
    if (!this.storageSupported || this.statusInFlight) return;
    this.statusInFlight = true;
    try {
      const url = `${BASE_URL}/api/storage/write?path=${encodeURIComponent(STORAGE_STATUS_PATH)}`;
      await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(snapshot),
      });
    } catch {
      // Non-fatal: status publishing is best-effort.
    } finally {
      this.statusInFlight = false;
    }
  }

  /**
   * Checks local on-device channels (Storage Mailbox + Settings). At most one check runs at a time.
   * Returns a command when a new instruction is observed, plus any updated AppConfig.
   */
  async check(currentConfig: AppConfig): Promise<{ command: AgentCommand | null; config: AppConfig }> {
    if (this.checkInFlight) {
      return { command: null, config: currentConfig };
    }
    this.checkInFlight = true;

    try {
      let nextConfig = currentConfig;

      // 1. Check on-device Storage Mailbox (local loopback read on device)
      if (this.storageSupported) {
        const storageCmd = await this.readStorageMailbox();
        if (storageCmd) {
          return { command: storageCmd, config: nextConfig };
        }
      }

      // 2. Periodically refresh Settings (time-throttled so fast mailbox polling doesn't spam settings)
      const now = Date.now();
      if (now - this.lastSettingsCheckAt >= SETTINGS_REFRESH_MS) {
        this.lastSettingsCheckAt = now;
        const loaded = await loadAppConfig();
        nextConfig = loaded;
        if (loaded.emotionSetting !== this.lastSettingsEmotion) {
          this.lastSettingsEmotion = loaded.emotionSetting;
          return {
            command: { emotion: loaded.emotionSetting, source: "settings" },
            config: nextConfig,
          };
        }
      }

      return { command: null, config: nextConfig };
    } finally {
      this.checkInFlight = false;
    }
  }

  private async readStorageMailbox(): Promise<AgentCommand | null> {
    try {
      const url = `${BASE_URL}/api/storage/read?path=${encodeURIComponent(STORAGE_CMD_PATH)}`;
      const res = await fetch(url);
      if (!res.ok) return null;
      const text = (await res.text()).trim();
      if (!text || text === this.lastStorageRaw) return null;
      this.lastStorageRaw = text;
      return parseCommandPayload(text, "storage");
    } catch {
      return null;
    }
  }
}

export function buildStatusSnapshot(
  emotion: EmotionId,
  mode: ControlMode,
  source: string,
): AgentStatusSnapshot {
  return {
    app: APP,
    version: manifest.version,
    emotion,
    mode,
    source,
    updatedAt: Date.now(),
    emotions: EMOTION_IDS,
  };
}
