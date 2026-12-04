/**
 * Display renderer for Hagemi Eyes.
 *
 * Front screen (72x16 RGB LED):
 *   - Plays native firmware `.anim` sections (`animations/hagemi_eyes.anim`) with continuous
 *     pixel-art micro-movements and zero per-frame JS redraw overhead.
 *   - Switching expressions blinks through: `<old>_out`, then `<new>_in`, then the `<new>` loop,
 *     chained on the firmware with `await_previous_end`.
 *   - Optionally overlays a tiny translucent HUD label for 1.5s when switching expressions.
 *
 * Back screen (160x80 monochrome OLED, right 12px reserved for system status bar):
 *   - Shows app title, current control mode (AUTO / MANUAL / AGENT), active emotion + kaomoji,
 *     and physical control legend. Only redrawn when state changes.
 */

import { device } from "@shared/device";
import type { DisplayDrawParams } from "@busy-app/busy-lib";
import manifest from "./appmeta/manifest.json";
import { EMOTIONS, type EmotionId } from "./emotions";
import type { ControlMode } from "./agentApi";

const APP = manifest.id;
const ANIM_ASSET_PATH = "animations/hagemi_eyes.anim";

type DrawElement = DisplayDrawParams["elements"][number];

export interface RenderState {
  readonly emotion: EmotionId;
  readonly mode: ControlMode;
  readonly hudText: string | null;
  readonly ledMood: boolean;
  readonly storageReady: boolean;
  readonly forceBack?: boolean;
}

export class EyesRenderer {
  private inFlight = false;
  private pending: RenderState | null = null;
  private lastEmotion: EmotionId | null = null;
  private lastHudVisible = false;
  private lastBackKey = "";

  /** Queues/coalesces a display update so at most one HTTP draw call is in flight. */
  schedule(state: RenderState): void {
    this.pending = state;
    if (!this.inFlight) {
      void this.flush();
    }
  }

  /** Clears all display elements gracefully on shutdown (ignores 409 during active focus timer). */
  async clear(): Promise<void> {
    this.pending = null;
    try {
      await device.DisplayClear({ application_name: APP });
    } catch {
      // On firmware 1.5.1, DisplayClear can return 409 if a focus session is active.
    }
  }

  private async flush(): Promise<void> {
    this.inFlight = true;
    try {
      while (this.pending !== null) {
        const next = this.pending;
        this.pending = null;
        await this.drawOnce(next);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      console.error(`${APP}: draw failed: ${msg}`);
    } finally {
      this.inFlight = false;
    }
  }

  private async drawOnce(state: RenderState): Promise<void> {
    const meta = EMOTIONS[state.emotion];
    const elements: DrawElement[] = [];

    const emotionChanged = state.emotion !== this.lastEmotion;
    const hudVisible = state.hudText !== null && state.hudText.length > 0;
    const prev = this.lastEmotion;

    // 1. Front 72x16 pixel art animation section (only resent when emotion changes!)
    //    Switching blinks through: `<prev>_out` (half shut) replaces the old loop at once, then
    //    `<next>_in` (closed, half open) and the `<next>` loop each wait for the one before.
    if (emotionChanged) {
      if (prev !== null) {
        await this.drawEyes(`${prev}_out`, false, false);
        await this.drawEyes(`${state.emotion}_in`, false, true);
      }
      elements.push(eyesElement(state.emotion, true, prev !== null));
    }

    // 2. Optional subtle front HUD pill when switching moods (auto-cleared after 1.4s)
    if (hudVisible && state.hudText !== null) {
      const label = state.hudText.toUpperCase();
      const boxW = Math.min(68, Math.max(24, label.length * 4 + 8));
      elements.push(
        {
          id: "hud_bg",
          type: "rectangle",
          display: "front",
          x: 36,
          y: 12,
          align: "center",
          width: boxW,
          height: 8,
          radius: 2,
          fill: "solid",
          fill_colors: ["#141028D8"],
          border_width: 0,
          z_index: 10,
        },
        {
          id: "hud_txt",
          type: "text",
          display: "front",
          x: 36,
          y: 12,
          align: "center",
          text: label,
          font: "tiny",
          color: "#FFF4FFFF",
          z_index: 11,
        },
      );
    }

    // 3. Back 160x80 OLED status dashboard (left 148px safe area; right 12px is system status bar)
    const backKey = `${state.emotion}|${state.mode}|${state.storageReady ? 1 : 0}`;
    if (state.forceBack || backKey !== this.lastBackKey) {
      const modeTag =
        state.mode === "agent" ? "API" : state.mode === "manual" ? "LOCK" : "AUTO";
      elements.push(
        {
          id: "back_title",
          type: "text",
          display: "back",
          x: 4,
          y: 4,
          align: "top_left",
          text: "HAGEMI EYES",
          font: "small",
          color: "#FFFFFFFF",
          z_index: 1,
        },
        {
          id: "back_mode",
          type: "text",
          display: "back",
          x: 144,
          y: 4,
          align: "top_right",
          text: modeTag,
          font: "small",
          color: "#CCCCCCFF",
          z_index: 1,
        },
        {
          id: "back_rule",
          type: "rectangle",
          display: "back",
          x: 4,
          y: 16,
          align: "top_left",
          width: 140,
          height: 1,
          fill: "solid",
          fill_colors: ["#666666FF"],
          border_width: 0,
          z_index: 1,
        },
        {
          id: "back_mood",
          type: "text",
          display: "back",
          x: 74,
          y: 33,
          align: "center",
          text: meta.label,
          font: "large",
          color: "#FFFFFFFF",
          z_index: 2,
        },
        {
          id: "back_face",
          type: "text",
          display: "back",
          x: 74,
          y: 51,
          align: "center",
          text: meta.kaomoji,
          font: "normal",
          color: "#BBBBBBFF",
          z_index: 2,
        },
        {
          id: "back_hint",
          type: "text",
          display: "back",
          x: 74,
          y: 72,
          align: "center",
          text: "WHEEL:MOOD OK:PAT",
          font: "small",
          color: "#888888FF",
          z_index: 2,
        },
      );
      this.lastBackKey = backKey;
    }

    // Clear HUD elements cleanly when transitioning from visible -> hidden
    if (!hudVisible && this.lastHudVisible) {
      try {
        await device.DisplayClear({
          application_name: APP,
          element_ids: ["hud_bg", "hud_txt"],
        });
      } catch {
        // Ignore clear error if already cleared
      }
    }

    if (elements.length > 0) {
      const payload: DisplayDrawParams = {
        application_name: APP,
        priority: 50,
        elements,
      };
      if (state.ledMood && emotionChanged) {
        payload.led_notification_color = meta.ledColor;
      }
      await device.DisplayDraw(payload);
    }

    this.lastEmotion = state.emotion;
    this.lastHudVisible = hudVisible;
  }

  private async drawEyes(section: string, loop: boolean, awaitPrevious: boolean): Promise<void> {
    await device.DisplayDraw({
      application_name: APP,
      priority: 50,
      elements: [eyesElement(section, loop, awaitPrevious)],
    });
  }
}

/** The front animation element; `section` is a loop name or a `<name>_out` / `<name>_in` transition. */
function eyesElement(section: string, loop: boolean, awaitPrevious: boolean): DrawElement {
  return {
    id: "eyes",
    type: "animation",
    display: "front",
    path: ANIM_ASSET_PATH,
    section,
    loop,
    await_previous_end: awaitPrevious,
    x: 0,
    y: 0,
    align: "top_left",
    z_index: 0,
  };
}
