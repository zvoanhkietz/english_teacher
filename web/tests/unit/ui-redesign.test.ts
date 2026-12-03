import { afterEach, describe, expect, it, vi } from "vitest";
import type { MicVad } from "../../src/audio/mic-vad";
import type { AudioOut } from "../../src/audio/speech-queue";
import { DEFAULT_AVATAR, DEFAULT_BACKGROUND } from "../../src/config";
import type { SpeechAudio } from "../../src/protocol";
import {
  defaultPreferences,
  loadPreferences,
  parsePreferences,
  savePreferences,
} from "../../src/state/preferences";
import { App } from "../../src/ui/app";
import { renderCaptions, renderCorrections } from "../../src/ui/captions";
import { buildLayout } from "../../src/ui/layout";

describe("preferences", () => {
  it("defaults, stored values and URL overrides", () => {
    expect(parsePreferences(null)).toEqual({
      avatar: DEFAULT_AVATAR,
      background: DEFAULT_BACKGROUND,
      denoise: true,
      chat: false, // hidden by default: listen, don't read
    });
    const stored = JSON.stringify({
      avatar: "haru",
      background: "cafe",
      denoise: false,
      chat: true,
    });
    expect(parsePreferences(stored)).toEqual({
      avatar: "haru",
      background: "cafe",
      denoise: false,
      chat: true,
    });
    expect(parsePreferences(stored, "?avatar=mao&bg=lounge")).toMatchObject({
      avatar: "mao",
      background: "lounge",
    });
  });

  it("ignores garbage and broken storage", () => {
    expect(parsePreferences("{not json")).toEqual(defaultPreferences());
    expect(parsePreferences(JSON.stringify({ avatar: "<script>", denoise: "yes" }))).toEqual(
      defaultPreferences(),
    );
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    } as unknown as Storage;
    expect(loadPreferences(broken, "")).toEqual(defaultPreferences());
    expect(() => savePreferences(broken, defaultPreferences())).not.toThrow();
    expect(loadPreferences(null, "?bg=cafe").background).toBe("cafe");
  });

  it("round-trips through storage", () => {
    const store = new Map<string, string>();
    const storage = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => store.set(k, v),
    } as unknown as Storage;
    savePreferences(storage, {
      avatar: "haru",
      background: "cafe",
      denoise: false,
      chat: true,
    });
    expect(loadPreferences(storage, "")).toEqual({
      avatar: "haru",
      background: "cafe",
      denoise: false,
      chat: true,
    });
  });
});

class FakeWs {
  static OPEN = 1;
  readyState = 0;
  binaryType = "";
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  send(d: unknown): void {
    this.sent.push(d);
  }
  close(): void {}
}

class SilentOut implements AudioOut {
  enqueue(_a: SpeechAudio, onEnded: () => void): void {
    onEnded();
  }
  stopAll(): void {}
  setGain(): void {}
  playedMsSince(): number {
    return 0;
  }
  now(): number {
    return 0;
  }
}

function setup() {
  vi.stubGlobal("WebSocket", FakeWs);
  const layout = buildLayout();
  document.body.replaceChildren(layout.root);
  const mics: { destroyed: boolean; options: { denoise: boolean } }[] = [];
  const saved: unknown[] = [];
  const reload = vi.fn();
  const ws = new FakeWs();
  const app = new App({
    layout,
    wsUrl: "ws://x",
    fetchToken: async () => "t",
    createSocket: () => ws as unknown as WebSocket,
    createAudio: async () => new SilentOut(),
    createMic: async (_cb, options) => {
      const record = { destroyed: false, options };
      mics.push(record);
      return {
        start: async () => undefined,
        pause: async () => undefined,
        setThresholds: () => undefined,
        destroy: async () => {
          record.destroyed = true;
        },
        echoCancellation: () => true,
        denoiseActive: () => options.denoise,
        health: () => ({ frames: 1, peak: 0.01, speech: 0.5, audio: "running" }),
        everySecond: vi.fn(),
      } as unknown as MicVad;
    },
    newId: () => "id",
    nowMs: () => 0,
    preferences: { avatar: "haru", background: "cafe", denoise: true, chat: false },
    savePreferences: (p) => saved.push(p),
    reload,
  });
  return { app, layout, mics, saved, reload, ws };
}

const flush = () => new Promise((r) => setTimeout(r, 0));

afterEach(() => vi.unstubAllGlobals());

describe("redesigned controls", () => {
  it("applies the chosen room and reflects preferences in the controls", () => {
    const { layout } = setup();
    expect(layout.backdrop.style.getPropertyValue("--bg-image")).toContain("/backgrounds/cafe.jpg");
    expect(layout.avatarSelect.value).toBe("haru");
    expect(layout.backgroundSelect.value).toBe("cafe");
    expect(layout.denoiseToggle.checked).toBe(true);
  });

  it("switching room is immediate; switching avatar saves and reloads", () => {
    const { layout, saved, reload } = setup();
    layout.backgroundSelect.value = "lounge";
    layout.backgroundSelect.dispatchEvent(new Event("change"));
    expect(layout.backdrop.style.getPropertyValue("--bg-image")).toContain("lounge");
    layout.avatarSelect.value = "hiyori";
    layout.avatarSelect.dispatchEvent(new Event("change"));
    expect(saved.at(-1)).toMatchObject({ avatar: "hiyori", background: "lounge" });
    expect(reload).toHaveBeenCalledOnce();
  });

  it("the conversation is the default tab; corrections show a count", () => {
    const { app, layout } = setup();
    expect(layout.captions.hidden).toBe(false);
    expect(layout.corrections.hidden).toBe(true);
    expect(layout.captions.textContent).toContain("Bấm nút micro");
    app.store.dispatch({
      type: "server",
      msg: { type: "correction", kind: "grammar", said: "I go", better: "I went", whyVi: "" },
    });
    expect(layout.correctionsTab.textContent).toBe("Sửa lỗi (1)");
    layout.correctionsTab.click();
    expect(layout.corrections.hidden).toBe(false);
    expect(layout.captions.hidden).toBe(true);
    expect(layout.correctionsTab.classList.contains("active")).toBe(true);
    layout.transcriptTab.click();
    expect(layout.captions.hidden).toBe(false);
  });

  it("toggling the noise filter mid-lesson rebuilds the microphone", async () => {
    const { app, layout, mics, saved, ws } = setup();
    await app.connect();
    ws.readyState = 1;
    ws.onopen?.();
    layout.startButton.click();
    await flush();
    expect(mics[0]?.options.denoise).toBe(true);
    layout.denoiseToggle.checked = false;
    layout.denoiseToggle.dispatchEvent(new Event("change"));
    await flush();
    expect(mics[0]?.destroyed).toBe(true);
    expect(mics[1]?.options.denoise).toBe(false);
    expect(saved.at(-1)).toMatchObject({ denoise: false });
  });

  it("the mic button shows start/stop state", async () => {
    const { app, layout, ws } = setup();
    await app.connect();
    ws.readyState = 1;
    ws.onopen?.();
    expect(layout.startButton.getAttribute("aria-label")).toBe("Bắt đầu buổi học");
    layout.startButton.click();
    await flush();
    expect(app.store.current.lessonActive).toBe(true);
    expect(layout.startButton.dataset.active).toBe("true");
    expect(layout.startButton.getAttribute("aria-label")).toBe("Kết thúc buổi học");
    expect(layout.doneButton.hidden).toBe(true);
  });

  it("the chat panel starts hidden and toggles with the button or C", async () => {
    const { app, layout, saved, ws } = setup();
    await app.connect();
    ws.readyState = 1;
    ws.onopen?.();
    expect(layout.root.dataset.chat).toBe("closed");
    layout.startButton.click();
    await flush();
    ws.onmessage?.({ data: JSON.stringify({ type: "state", state: "thinking" }) });
    expect(layout.headCue.hidden).toBe(false); // the cloud beside her head: also with no chat
    expect(layout.headCue.dataset.cue).toBe("thinking");
    layout.chatToggle.click();
    expect(layout.root.dataset.chat).toBe("open");
    expect(layout.chatToggle.getAttribute("aria-pressed")).toBe("true");
    expect(layout.headCue.hidden).toBe(false);
    expect(saved.at(-1)).toMatchObject({ chat: true });
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "c" }));
    expect(layout.root.dataset.chat).toBe("closed");
  });
});

describe("conversation rendering", () => {
  it("chat bubbles and empty states", () => {
    const captions = document.createElement("section");
    renderCaptions(captions, []);
    expect(captions.querySelector(".empty")).not.toBeNull();
    renderCaptions(captions, [
      { id: "t", who: "teacher", lang: "en", text: "Hi" },
      { id: "u", who: "learner", lang: "en", text: "Hello" },
    ]);
    expect(captions.querySelectorAll(".caption.teacher, .caption.learner")).toHaveLength(2);
    const corrections = document.createElement("section");
    renderCorrections(corrections, []);
    expect(corrections.textContent).toContain("Lỗi được sửa");
  });
});

describe("incremental chat", () => {
  it("keeps existing bubbles, updates growing text and adds only new ones", () => {
    const root = document.createElement("section");
    const a = { id: "t-1-en", who: "teacher" as const, lang: "en", text: "Hi" };
    renderCaptions(root, [a]);
    const first = root.querySelector(".caption");
    renderCaptions(root, [{ ...a, text: "Hi there!" }]);
    expect(root.querySelector(".caption")).toBe(first); // same node, not re-created
    expect(first?.textContent).toContain("Hi there!");
    const b = { id: "u-9", who: "learner" as const, lang: "en", text: "Hello" };
    renderCaptions(root, [{ ...a, text: "Hi there!" }, b]);
    expect(root.querySelectorAll(".caption")).toHaveLength(2);
    expect(root.querySelector(".caption")).toBe(first);
    expect(root.querySelectorAll(".caption")[1]?.classList.contains("learner")).toBe(true);
  });

  it("drops bubbles that fell off the history and skips identical renders", () => {
    const root = document.createElement("section");
    const list = [
      { id: "1", who: "teacher" as const, lang: "en", text: "one" },
      { id: "2", who: "learner" as const, lang: "en", text: "two" },
    ];
    renderCaptions(root, list);
    const before = root.innerHTML;
    renderCaptions(root, list);
    expect(root.innerHTML).toBe(before);
    renderCaptions(root, [list[1] as (typeof list)[number]]);
    expect(root.querySelectorAll(".caption")).toHaveLength(1);
    expect(root.textContent).toContain("two");
  });
});
