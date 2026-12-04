/**
 * Hagemi Eyes — Pixel art Gemini-chan animated eyes for BUSY Bar.
 *
 * Features:
 *   - 12 vivid, continuously animated pixel art expressions (never static) played via `.anim`
 *   - Autonomous weighted random emotion switching when idle
 *   - Physical hardware controls:
 *       * Wheel (encoder)  : cycle expressions manually
 *       * OK (short press) : head pat (blissful/happy reaction!)
 *       * OK (long press)  : playful poke (surprised -> annoyed -> dizzy!)
 *       * Start (short)    : toggle Auto-Idle cycling vs Locked expression
 *       * Start (long)     : jump to a random expression immediately
 *       * Back (short)     : exit cleanly
 *   - Agent Control API:
 *       * On-device Storage Mailbox (`/ext/apps_data/com.rabimimi.busybar.hagemi/command.json`)
 *       * BUSY Bar Settings API (`emotion` setting fallback for firmware 1.3.1)
 */

import manifest from "./appmeta/manifest.json";
import {
  EMOTIONS,
  pickRandomIdleEmotion,
  stepEmotion,
  type EmotionId,
} from "./emotions";
import { DEFAULT_CONFIG, loadAppConfig, type AppConfig } from "./config";
import {
  AgentBridge,
  buildStatusSnapshot,
  type AgentCommand,
  type ControlMode,
} from "./agentApi";
import { EyesRenderer } from "./renderer";

const APP = manifest.id;
const HUD_DURATION_MS = 1400;
const REACTION_DURATION_MS = 4500;
const POKE_SEQUENCE: readonly EmotionId[] = ["surprised", "annoyed", "dizzy"];
const PAT_SEQUENCE: readonly EmotionId[] = ["pat", "happy", "starry"];

function main(): void {
  let stopped = false;
  let config: AppConfig = DEFAULT_CONFIG;
  let emotion: EmotionId = "idle";
  let mode: ControlMode = "auto";
  let source = "startup";
  let hudText: string | null = null;
  let pokeCount = 0;
  let patCount = 0;

  let idleTimer: ReturnType<typeof setTimeout> | null = null;
  let hudTimer: ReturnType<typeof setTimeout> | null = null;
  let revertTimer: ReturnType<typeof setTimeout> | null = null;
  let mailboxTimer: ReturnType<typeof setInterval> | null = null;

  const renderer = new EyesRenderer();
  const agent = new AgentBridge();

  const report = (err: unknown): void => {
    const msg = err instanceof Error ? err.message : String(err);
    console.error(`${APP}: ${msg}`);
  };

  function clearIdleTimer(): void {
    if (idleTimer !== null) {
      clearTimeout(idleTimer);
      idleTimer = null;
    }
  }

  function clearHudTimer(): void {
    if (hudTimer !== null) {
      clearTimeout(hudTimer);
      hudTimer = null;
    }
  }

  function clearRevertTimer(): void {
    if (revertTimer !== null) {
      clearTimeout(revertTimer);
      revertTimer = null;
    }
  }

  function renderNow(forceBack = false): void {
    if (stopped) return;
    renderer.schedule({
      emotion,
      mode,
      hudText: config.showHud ? hudText : null,
      ledMood: config.ledMood,
      storageReady: agent.isStorageSupported(),
      forceBack,
    });
  }

  function flashHud(text: string): void {
    clearHudTimer();
    if (!config.showHud) return;
    hudText = text;
    renderNow();
    hudTimer = setTimeout(() => {
      hudTimer = null;
      hudText = null;
      renderNow();
    }, HUD_DURATION_MS);
  }

  function syncStatus(): void {
    if (stopped) return;
    void agent.publishStatus(buildStatusSnapshot(emotion, mode, source)).catch(report);
  }

  function scheduleNextIdleSwitch(): void {
    clearIdleTimer();
    if (stopped || mode !== "auto") return;

    // Blend user's configured interval with natural per-mood cadence and gentle +/-25% jitter
    const baseMs = Math.max(5000, config.idleIntervalMs);
    const moodBias = EMOTIONS[emotion].idleHoldMs / 10_000;
    const jitter = 0.75 + Math.random() * 0.5;
    const delayMs = Math.max(4000, Math.round(baseMs * Math.min(1.4, Math.max(0.6, moodBias)) * jitter));

    idleTimer = setTimeout(() => {
      idleTimer = null;
      if (stopped || mode !== "auto") return;
      const next = pickRandomIdleEmotion(emotion);
      setEmotion(next, "auto", "idle_cycle", false);
    }, delayMs);
  }

  function setEmotion(
    nextEmotion: EmotionId,
    nextMode: ControlMode,
    nextSource: string,
    showLabel: boolean,
    customHudLabel?: string,
  ): void {
    if (stopped) return;
    emotion = nextEmotion;
    mode = nextMode;
    source = nextSource;

    if (showLabel) {
      flashHud(customHudLabel ?? EMOTIONS[nextEmotion].label);
    } else {
      renderNow();
    }

    if (nextMode === "auto") {
      scheduleNextIdleSwitch();
    } else {
      clearIdleTimer();
    }

    syncStatus();
  }

  function triggerTemporaryReaction(target: EmotionId, label: string, reactionSource: string): void {
    const prevMode = mode;
    const prevEmotion = emotion;
    clearRevertTimer();
    clearIdleTimer();

    setEmotion(target, prevMode === "agent" ? "agent" : "manual", reactionSource, true, label);

    revertTimer = setTimeout(() => {
      revertTimer = null;
      if (stopped) return;
      if (prevMode === "auto") {
        setEmotion("idle", "auto", "reaction_done", false);
      } else {
        setEmotion(prevEmotion, prevMode, "reaction_done", false);
      }
    }, REACTION_DURATION_MS);
  }

  function applyAgentCommand(cmd: AgentCommand): void {
    clearRevertTimer();
    if (cmd.emotion === "auto") {
      const next = emotion === "dizzy" || emotion === "annoyed" ? "idle" : emotion;
      setEmotion(next, "auto", `api:${cmd.source}`, true, "AUTO ON");
      return;
    }

    setEmotion(cmd.emotion, "agent", `api:${cmd.source}`, true, cmd.label);

    if (cmd.ttlMs !== undefined && cmd.ttlMs > 0) {
      revertTimer = setTimeout(() => {
        revertTimer = null;
        if (stopped) return;
        setEmotion("idle", "auto", "api_ttl_end", false);
      }, cmd.ttlMs);
    }
  }

  function startMailboxWatcher(): void {
    if (mailboxTimer !== null) {
      clearInterval(mailboxTimer);
      mailboxTimer = null;
    }
    if (stopped) return;

    mailboxTimer = setInterval(() => {
      if (stopped) return;
      void agent
        .check(config)
        .then(({ command, config: updatedConfig }) => {
          if (stopped) return;
          const pollChanged = updatedConfig.pollIntervalMs !== config.pollIntervalMs;
          config = updatedConfig;
          if (pollChanged) {
            startMailboxWatcher();
          }
          if (command) {
            applyAgentCommand(command);
          }
        })
        .catch(report);
    }, config.pollIntervalMs);
  }

  // Physical button and encoder wheel input handling (`short` for taps, `long` for holds)
  const unbind = listen("input", (event) => {
    if (stopped) return;

    if (event.key === "back" && event.action === "short") {
      shutdown();
      return;
    }

    if (event.key === "encoder") {
      clearRevertTimer();
      pokeCount = 0;
      const next = stepEmotion(emotion, event.delta);
      setEmotion(next, "manual", "wheel", true);
      return;
    }

    if (event.key === "ok" && event.action === "short") {
      // Short OK = affectionate head pat! Calms her down if annoyed/sleepy.
      pokeCount = 0;
      const target =
        emotion === "annoyed" || emotion === "sleepy"
          ? "pat"
          : PAT_SEQUENCE[patCount % PAT_SEQUENCE.length];
      patCount += 1;
      triggerTemporaryReaction(target, target === "pat" ? "PAT PAT" : EMOTIONS[target].label, "button:pat");
      return;
    }

    if (event.key === "ok" && event.action === "long") {
      // Long OK = playful poke escalation (surprised -> pout -> dizzy)
      const target = POKE_SEQUENCE[Math.min(pokeCount, POKE_SEQUENCE.length - 1)];
      pokeCount = (pokeCount + 1) % POKE_SEQUENCE.length;
      triggerTemporaryReaction(target, "HEY!", "button:poke");
      return;
    }

    if (event.key === "start" && event.action === "short") {
      // Short Start = toggle Auto-Idle cycling vs Locked expression
      clearRevertTimer();
      if (mode === "auto") {
        setEmotion(emotion, "manual", "button:lock", true, "LOCKED");
      } else {
        setEmotion(emotion, "auto", "button:auto", true, "AUTO ON");
      }
      return;
    }

    if (event.key === "start" && event.action === "long") {
      // Long Start = surprise me with a fresh random expression right now!
      clearRevertTimer();
      const next = pickRandomIdleEmotion(emotion);
      setEmotion(next, "auto", "button:random", true);
    }
  });

  function shutdown(): void {
    if (stopped) return;
    stopped = true;
    clearIdleTimer();
    clearHudTimer();
    clearRevertTimer();
    if (mailboxTimer !== null) {
      clearInterval(mailboxTimer);
      mailboxTimer = null;
    }
    void renderer.clear().finally(() => {
      // Defer unbind so the input callback finishes cleanly before runtime exits.
      setTimeout(unbind, 0);
    });
  }

  // Bootstrap: draw initial eyes immediately, then load settings and watch the storage mailbox.
  async function bootstrap(): Promise<void> {
    config = await loadAppConfig();
    if (stopped) return;

    await agent.init(config);
    if (stopped) return;

    if (config.emotionSetting === "auto") {
      setEmotion("idle", "auto", "startup", false);
    } else {
      setEmotion(config.emotionSetting, "manual", "settings", false);
    }
    renderNow(true);
    startMailboxWatcher();
  }

  // Draw immediately on launch so the screen never sits on "Loading..."
  renderNow(true);
  void bootstrap().catch(report);
}

main();
