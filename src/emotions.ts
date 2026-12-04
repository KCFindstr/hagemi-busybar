/**
 * Emotion catalog, metadata, aliases, and weighted idle mood picker for Hagemi Eyes.
 */

export const EMOTION_IDS = [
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
] as const;

export type EmotionId = (typeof EMOTION_IDS)[number];

export interface EmotionMeta {
  readonly id: EmotionId;
  /** Short ASCII label for HUD and back screen. */
  readonly label: string;
  /** ASCII kaomoji shown on the monochrome back OLED. */
  readonly kaomoji: string;
  /** Optional status LED tint (#RRGGBBAA). */
  readonly ledColor: string;
  /** Relative weight during autonomous idle transitions (0 = never picked randomly). */
  readonly idleWeight: number;
  /** Suggested hold time in ms when randomly selected during idle. */
  readonly idleHoldMs: number;
}

export const EMOTIONS: Readonly<Record<EmotionId, EmotionMeta>> = {
  idle: {
    id: "idle",
    label: "IDLE",
    kaomoji: "(o_o)",
    ledColor: "#9680FFFF",
    idleWeight: 26,
    idleHoldMs: 14000,
  },
  happy: {
    id: "happy",
    label: "HAPPY",
    kaomoji: "(^ ^)",
    ledColor: "#FF68C2FF",
    idleWeight: 14,
    idleHoldMs: 8000,
  },
  thinking: {
    id: "thinking",
    label: "THINKING",
    kaomoji: "(-_-?)",
    ledColor: "#5CE8FFFF",
    idleWeight: 14,
    idleHoldMs: 10000,
  },
  working: {
    id: "working",
    label: "WORKING",
    kaomoji: "(>_<)b",
    ledColor: "#6E94FFFF",
    idleWeight: 10,
    idleHoldMs: 10000,
  },
  searching: {
    id: "searching",
    label: "SEARCHING",
    kaomoji: "(o_O)",
    ledColor: "#5CE8FFFF",
    idleWeight: 10,
    idleHoldMs: 9000,
  },
  wink: {
    id: "wink",
    label: "PROUD",
    kaomoji: "(^_~)",
    ledColor: "#FFD634FF",
    idleWeight: 11,
    idleHoldMs: 7000,
  },
  surprised: {
    id: "surprised",
    label: "SURPRISED",
    kaomoji: "(O_O!)",
    ledColor: "#FFE266FF",
    idleWeight: 4,
    idleHoldMs: 5000,
  },
  starry: {
    id: "starry",
    label: "STARRY",
    kaomoji: "(*_*)",
    ledColor: "#DC88FFFF",
    idleWeight: 9,
    idleHoldMs: 8000,
  },
  pat: {
    id: "pat",
    label: "HEAD PAT",
    kaomoji: "(^w^)",
    ledColor: "#FF5886FF",
    idleWeight: 4,
    idleHoldMs: 7000,
  },
  sleepy: {
    id: "sleepy",
    label: "SLEEPY",
    kaomoji: "(-.-)zZ",
    ledColor: "#4A78CCFF",
    idleWeight: 8,
    idleHoldMs: 12000,
  },
  annoyed: {
    id: "annoyed",
    label: "POUT",
    kaomoji: "(>_<)#",
    ledColor: "#FF3050FF",
    idleWeight: 3,
    idleHoldMs: 6000,
  },
  dizzy: {
    id: "dizzy",
    label: "DIZZY",
    kaomoji: "(@_@)",
    ledColor: "#CF2890FF",
    idleWeight: 0,
    idleHoldMs: 6000,
  },
};

/** Friendly aliases accepted by the agent control API (inspired by Hagemi / CrossPet states). */
const EMOTION_ALIASES: Readonly<Record<string, EmotionId>> = {
  // Core names
  idle: "idle",
  calm: "idle",
  rest: "idle",
  default: "idle",
  happy: "happy",
  cheer: "happy",
  done: "happy",
  success: "happy",
  joy: "happy",
  thinking: "thinking",
  think: "thinking",
  deepthink: "thinking",
  ponder: "thinking",
  working: "working",
  work: "working",
  coding: "working",
  writing: "working",
  reading: "working",
  running: "working",
  busy: "working",
  focus: "working",
  searching: "searching",
  search: "searching",
  curious: "searching",
  scan: "searching",
  wink: "wink",
  proud: "wink",
  smug: "wink",
  subagents: "wink",
  delegating: "wink",
  surprised: "surprised",
  alert: "surprised",
  asking: "surprised",
  needs_you: "surprised",
  shock: "surprised",
  starry: "starry",
  excited: "starry",
  amazed: "starry",
  gift: "starry",
  refilled: "starry",
  pat: "pat",
  pet: "pat",
  petted: "pat",
  love: "pat",
  bliss: "pat",
  purr: "pat",
  sleepy: "sleepy",
  sleep: "sleepy",
  sleeping: "sleepy",
  tired: "sleepy",
  yawn: "sleepy",
  low_quota: "sleepy",
  annoyed: "annoyed",
  pout: "annoyed",
  angry: "annoyed",
  puffed: "annoyed",
  redhot: "annoyed",
  jealous: "annoyed",
  sulk: "annoyed",
  dizzy: "dizzy",
  error: "dizzy",
  oops: "dizzy",
  confused: "dizzy",
  shaken: "dizzy",
};

/** Resolves an emotion name or alias to a canonical EmotionId, or null if unrecognized. */
export function resolveEmotion(input: unknown): EmotionId | null {
  if (typeof input !== "string") return null;
  const key = input.trim().toLowerCase().replace(/[\s-]+/g, "_");
  return EMOTION_ALIASES[key] ?? null;
}

/** Steps forward or backward through the ordered emotion list with wrap-around. */
export function stepEmotion(current: EmotionId, delta: number): EmotionId {
  const idx = EMOTION_IDS.indexOf(current);
  const base = idx >= 0 ? idx : 0;
  const len = EMOTION_IDS.length;
  const next = (((base + delta) % len) + len) % len;
  return EMOTION_IDS[next];
}

/** Picks a weighted random emotion different from the current one so idle transitions feel organic. */
export function pickRandomIdleEmotion(current: EmotionId): EmotionId {
  let total = 0;
  for (const id of EMOTION_IDS) {
    if (id === current) continue;
    total += EMOTIONS[id].idleWeight;
  }
  if (total <= 0) return "idle";

  let roll = Math.random() * total;
  for (const id of EMOTION_IDS) {
    if (id === current) continue;
    const w = EMOTIONS[id].idleWeight;
    if (w <= 0) continue;
    roll -= w;
    if (roll <= 0) return id;
  }
  return "idle";
}
