/**
 * Typed application configuration read from BUSY Bar's settings API.
 */
import { loadValues, type SettingsValues } from "@shared/settings";
import { resolveEmotion, type EmotionId } from "./emotions";

export interface AppConfig {
  /** "auto" enables random idle mood cycling; an EmotionId locks to that expression. */
  readonly emotionSetting: "auto" | EmotionId;
  /** Interval in milliseconds between autonomous random mood changes in Auto mode. */
  readonly idleIntervalMs: number;
  /** Briefly overlay the emotion name on the front display when switching. */
  readonly showHud: boolean;
  /** Pulse the device status LED softly on mood switch. */
  readonly ledMood: boolean;
  /** Interval in milliseconds for polling the on-device Storage Mailbox. */
  readonly pollIntervalMs: number;
}

export const DEFAULT_CONFIG: AppConfig = {
  emotionSetting: "auto",
  idleIntervalMs: 14_000,
  showHud: true,
  ledMood: false,
  pollIntervalMs: 2000,
};

function clampInt(value: unknown, fallback: number, min: number, max: number): number {
  if (typeof value !== "number" || !Number.isFinite(value)) return fallback;
  return Math.max(min, Math.min(max, Math.round(value)));
}

export function parseConfig(raw: SettingsValues | null): AppConfig {
  if (!raw) return DEFAULT_CONFIG;

  let emotionSetting: "auto" | EmotionId = DEFAULT_CONFIG.emotionSetting;
  if (typeof raw.emotion === "string") {
    const trimmed = raw.emotion.trim().toLowerCase();
    if (trimmed === "auto") {
      emotionSetting = "auto";
    } else {
      const resolved = resolveEmotion(trimmed);
      if (resolved) emotionSetting = resolved;
    }
  }

  const idleSec = clampInt(raw.idle_interval_sec, 14, 5, 300);
  const showHud = typeof raw.show_hud === "boolean" ? raw.show_hud : DEFAULT_CONFIG.showHud;
  const ledMood = typeof raw.led_mood === "boolean" ? raw.led_mood : DEFAULT_CONFIG.ledMood;
  const pollIntervalMs = clampInt(raw.poll_interval_ms, DEFAULT_CONFIG.pollIntervalMs, 500, 10_000);

  return {
    emotionSetting,
    idleIntervalMs: idleSec * 1000,
    showHud,
    ledMood,
    pollIntervalMs,
  };
}

export async function loadAppConfig(): Promise<AppConfig> {
  const values = await loadValues();
  return parseConfig(values);
}
