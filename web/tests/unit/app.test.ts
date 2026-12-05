import { afterEach, describe, expect, it, vi } from "vitest";
import type { MicCallbacks, MicVad } from "../../src/audio/mic-vad";
import type { AudioOut } from "../../src/audio/speech-queue";
import type { AvatarHandle } from "../../src/avatar/types";
import type { CameraHandle } from "../../src/camera/camera";
import { decodeBinary, encodeBinary, type SpeechAudio } from "../../src/protocol";
import { App, END_WAIT_MS, MISSION_CARD_S } from "../../src/ui/app";
import { buildLayout } from "../../src/ui/layout";
import { CAMERA_MISSION_TYPES, needsCamera } from "../../src/ui/mission-card";

class FakeWs {
  static OPEN = 1;
  readyState = 0;
  binaryType = "";
  sent: (string | ArrayBuffer)[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  send(data: string | ArrayBuffer): void {
    this.sent.push(data);
  }
  close(): void {
    this.onclose?.({ code: 1000 });
  }
  json(): { type: string }[] {
    return this.sent.filter((d): d is string => typeof d === "string").map((d) => JSON.parse(d));
  }
  server(msg: object): void {
    this.onmessage?.({ data: JSON.stringify(msg) });
  }
}

class FakeOut implements AudioOut {
  ended: (() => void)[] = [];
  enqueue(_audio: SpeechAudio, onEnded: () => void): void {
    this.ended.push(onEnded);
  }
  stopAll(): void {
    this.ended = [];
  }
  setGain(): void {}
  playedMsSince(): number {
    return 0;
  }
  now(): number {
    return 0;
  }
}

interface SetupOpts {
  micFails?: boolean;
  aec?: boolean;
  avatar?: AvatarHandle | "fails";
  camera?: CameraHandle | "denied";
  /** Keep the camera switch as the app starts with it (off). */
  cameraLeftOff?: boolean;
  onLessonSaved?: (lessonId: string) => void;
  onReportReady?: (lessonId: string) => void;
  onExit?: () => void;
  onBusy?: (code: string, text: string) => void;
  encodeUtterance?: (audio: Float32Array) => Promise<Uint8Array | null>;
  createPeer?: (stun: readonly string[]) => RTCPeerConnection;
  /** Ids handed out in turn (then "id-1"). */
  ids?: string[];
}

function setup(opts: SetupOpts = {}) {
  vi.stubGlobal("WebSocket", FakeWs);
  const layout = buildLayout();
  document.body.replaceChildren(layout.root);
  // the camera is off until asked for; these tests are about a learner who turned it on
  if (opts.camera !== undefined && !opts.cameraLeftOff) layout.cameraToggle.checked = true;
  const sockets: FakeWs[] = [];
  let mic: MicCallbacks | null = null;
  let tick: () => void = () => undefined;
  const micOptions: { denoise: boolean }[] = [];
  const micApi = {
    wake: vi.fn(),
    start: vi.fn(async () => undefined),
    pause: vi.fn(async () => undefined),
    setThresholds: vi.fn(),
    destroy: vi.fn(async () => undefined),
    echoCancellation: () => opts.aec ?? true,
    health: () => ({ frames: 1, peak: 0.01, speech: 0.5, audio: "running" }),
    everySecond: vi.fn(),
  };
  const out = new FakeOut();
  const app = new App({
    layout,
    wsUrl: "ws://x/ws",
    fetchToken: async () => "tok",
    createSocket: () => {
      const ws = new FakeWs();
      sockets.push(ws);
      return ws as unknown as WebSocket;
    },
    createAudio: async () => out,
    createMic: async (cb, options) => {
      if (opts.micFails) throw new Error("denied");
      mic = cb;
      micOptions.push(options);
      return micApi as unknown as MicVad;
    },
    newId: () => opts.ids?.shift() ?? "id-1",
    nowMs: () => 100_000,
    createAvatar:
      opts.avatar === undefined
        ? undefined
        : async () => {
            if (opts.avatar === "fails") throw new Error("webgl");
            return opts.avatar as AvatarHandle;
          },
    startCamera:
      opts.camera === undefined
        ? undefined
        : async () => {
            if (opts.camera === "denied") throw new Error("NotAllowedError");
            return opts.camera as CameraHandle;
          },
    onLessonSaved: opts.onLessonSaved,
    onReportReady: opts.onReportReady,
    onExit: opts.onExit,
    onBusy: opts.onBusy,
    encodeUtterance: opts.encodeUtterance,
    createPeer: opts.createPeer,
    everySecond: (run) => {
      tick = run;
      return () => undefined;
    },
  });
  const ws = () => sockets[0] as FakeWs;
  const open = async () => {
    await app.connect();
    ws().readyState = 1;
    ws().onopen?.();
  };
  const seconds = (n: number) => {
    for (let i = 0; i < n; i += 1) tick();
  };
  return {
    app,
    layout,
    ws,
    open,
    out,
    micApi,
    micOptions,
    seconds,
    mic: () => mic as MicCallbacks,
    sockets,
  };
}

const flush = () => new Promise((r) => setTimeout(r, 0));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("connects, starts a lesson and plays the teacher's turn", async () => {
    const { app, layout, ws, open, out, micApi, mic } = setup();
    await open();
    expect(ws().json()[0]).toMatchObject({ type: "hello", token: "tok" });
    expect(layout.startButton.disabled).toBe(false);

    layout.startButton.click();
    await flush();
    expect(micApi.start).toHaveBeenCalled();
    expect(ws().json().at(-2)).toEqual({ type: "lesson.start", avatar: "mao" });
    // the panel is closed by default: the server is told, so listening counts in full
    expect(ws().json().at(-1)).toEqual({ type: "ui.chat", open: false });
    expect(app.store.current.lessonActive).toBe(true);

    ws().server({ type: "state", state: "listening" });
    expect(layout.root.dataset.turn).toBe("you");
    layout.hintButton.click(); // stuck: ask Emma for example answers
    expect(ws().json().at(-1)).toEqual({ type: "hint.request" });
    mic().onSpeechStart();
    expect(layout.root.dataset.turn).toBe("you-speaking");
    mic().onMisfire();

    ws().server({ type: "state", state: "speaking" });
    expect(layout.root.dataset.turn).toBe("emma-speaking");
    expect(layout.hintButton.hidden).toBe(true);
    ws().server({ type: "speech.segment", turnId: 1, segmentId: 0, lang: "en", text: "Hi!" });
    const frame = encodeBinary(
      { type: "speech.audio", turnId: 1, segmentId: 0, seq: 0, sampleRate: 24000, last: true },
      new Int16Array(4).buffer,
    );
    ws().onmessage?.({ data: frame });
    expect(layout.captions.textContent).toContain("Hi!");
    expect(micApi.setThresholds).toHaveBeenCalled(); // echo guard while teacher talks
    out.ended.shift()?.();
    expect(ws().json().at(-1)).toEqual({ type: "playback.idle", turnId: 1 });
  });

  it("sends a recording compressed when the browser can, and notes when it arrived", async () => {
    const ogg = Uint8Array.from([79, 103, 103, 83, 9]);
    const { layout, ws, open, mic } = setup({ encodeUtterance: async () => ogg });
    await open();
    ws().server({ type: "ready", models: {}, opus: true });
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onSpeechRealStart();
    mic().onSpeechEnd(new Float32Array(1600));
    await flush();
    const bin = ws().sent.find((d): d is ArrayBuffer => d instanceof ArrayBuffer);
    const { header, payload } = decodeBinary(bin as ArrayBuffer);
    expect(header).toMatchObject({ utteranceId: "id-1", codec: "opus", overlap: false });
    expect([...new Uint8Array(payload)]).toEqual([...ogg]);
    ws().server({ type: "utterance.received", utteranceId: "id-1", ok: true });
    expect(ws().json().at(-1)).toMatchObject({
      type: "diag",
      what: "upload",
      detail: expect.stringMatching(/^ms=0 held=0 kb=0\.\d codec=opus$/),
    });
  });

  it("sends what was said so far ahead, marks the recording that only added silence, and times the wait", async () => {
    const { layout, ws, open, mic } = setup({ ids: ["p1", "u1"] });
    await open();
    ws().server({ type: "ready", models: {}, opus: false, early: true });
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onSpeechRealStart();
    mic().onPreview?.(new Float32Array([0.1, 0.2]));
    mic().onSpeechEnd(new Float32Array([0.1, 0.2, 0, 0]), { sentAhead: true, quietMs: 900 });
    const frames = ws()
      .sent.filter((d): d is ArrayBuffer => d instanceof ArrayBuffer)
      .map(
        (b) =>
          decodeBinary(b).header as { utteranceId: string; preview?: boolean; earlyId?: string },
      );
    expect(frames.map((h) => [h.utteranceId, h.preview, h.earlyId])).toEqual([
      ["p1", true, undefined],
      ["u1", undefined, "p1"],
    ]);
    ws().server({ type: "speech.segment", turnId: 2, segmentId: 0, lang: "en", text: "Nice!" });
    ws().onmessage?.({
      data: encodeBinary(
        { type: "speech.audio", turnId: 2, segmentId: 0, seq: 0, sampleRate: 24000, last: true },
        new Int16Array(4).buffer,
      ),
    });
    // from the learner's last word (900 ms before the detector ended) to Emma's voice
    expect(
      ws()
        .json()
        .find((m) => (m as { what?: string }).what === "wait"),
    ).toMatchObject({
      type: "diag",
      detail: "ms=900 ahead=1",
    });
  });

  it("notes when her reply's first audio came, by which road, and plays it once", async () => {
    const { layout, ws, open, mic, out } = setup({ ids: ["u1"] });
    await open();
    ws().server({ type: "ready", models: {} });
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    const piece = encodeBinary(
      {
        type: "speech.audio",
        turnId: 1,
        segmentId: 0,
        seq: 0,
        sampleRate: 24000,
        last: true,
        order: 0,
      },
      new Int16Array(512).buffer,
    );
    ws().onmessage?.({ data: piece });
    ws().onmessage?.({ data: piece }); // a second copy of the same piece: played once
    const arrive = ws()
      .json()
      .filter((m) => (m as { what?: string }).what === "arrive");
    expect(arrive).toEqual([
      expect.objectContaining({ type: "diag", detail: "ms=0 kb=1.0 via=socket" }),
    ]);
    expect(out.ended).toHaveLength(1);
  });

  it("sends nothing ahead to a server that does not transcribe previews", async () => {
    const { layout, ws, open, mic } = setup({ ids: ["u1"] });
    await open();
    ws().server({ type: "ready", models: {} });
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onPreview?.(new Float32Array([0.1]));
    mic().onSpeechEnd(new Float32Array([0.1, 0]), { sentAhead: true, quietMs: 0 });
    const ids = ws()
      .sent.filter((d): d is ArrayBuffer => d instanceof ArrayBuffer)
      .map((b) => decodeBinary(b).header as { utteranceId: string; earlyId?: string });
    expect(ids).toEqual([expect.objectContaining({ utteranceId: "u1" })]);
    expect(ids[0]?.earlyId).toBeUndefined();
  });

  it("sends raw samples to a server that does not read compressed recordings", async () => {
    const encode = vi.fn(async () => Uint8Array.from([1]));
    const { layout, ws, open, mic } = setup({ encodeUtterance: encode });
    await open();
    ws().server({ type: "ready", models: {} }); // an older server says nothing about it
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    const bin = ws().sent.find((d): d is ArrayBuffer => d instanceof ArrayBuffer);
    const { header, payload } = decodeBinary(bin as ArrayBuffer);
    expect((header as { codec?: string }).codec).toBeUndefined();
    expect(payload.byteLength).toBe(8);
    expect(encode).not.toHaveBeenCalled();
  });

  it("does not send words that were being said while the lesson was still opening", async () => {
    const { layout, ws, open, mic, micApi } = setup();
    await open();
    // the microphone opens before the lesson does: someone in the room is already talking
    micApi.start.mockImplementation(async () => {
      mic().onSpeechStart();
      return undefined;
    });
    layout.startButton.click();
    await flush();
    const binaries = () => ws().sent.filter((d) => d instanceof ArrayBuffer).length;
    const announced = () =>
      ws()
        .json()
        .filter((m) => m.type === "speech.started").length;
    // the lesson is open by now, but this sound is not part of it: announcing it would make
    // Emma hold her greeting for a recording that never comes (journal 2026-12-02 19:58)
    mic().onSpeechRealStart();
    expect(announced()).toBe(0);
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    expect(binaries()).toBe(0);
    expect(ws().json().at(-1)).toMatchObject({ type: "diag", what: "vad.early" });
    mic().onSpeechStart(); // said during the lesson: announced and sent as before
    mic().onSpeechRealStart();
    expect(announced()).toBe(1);
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    expect(binaries()).toBe(1);
  });

  it("answers the server's offer of a direct path and notes the road in the journal", async () => {
    const offers: string[] = [];
    const peer = {
      iceGatheringState: "complete",
      localDescription: { sdp: "my answer" },
      ondatachannel: null,
      onicegatheringstatechange: null,
      setRemoteDescription: async (d: { sdp: string }) => {
        offers.push(d.sdp);
      },
      createAnswer: async () => ({ type: "answer", sdp: "my answer" }),
      setLocalDescription: async () => undefined,
      close: () => undefined,
    };
    const stuns: (readonly string[])[] = [];
    const { layout, ws, open, seconds } = setup({
      createPeer: (stun) => {
        stuns.push(stun);
        return peer as unknown as RTCPeerConnection;
      },
    });
    await open();
    expect(ws().json()[0]).toMatchObject({ type: "hello", direct: true });
    ws().server({ type: "rtc.offer", sdp: "the offer", stun: ["stun:a"] });
    await flush();
    expect(offers).toEqual(["the offer"]);
    expect(stuns).toEqual([["stun:a"]]);
    expect(ws().json().at(-1)).toEqual({ type: "rtc.answer", sdp: "my answer" });
    // the channel never opened here: the lesson's reports say it goes by the socket
    layout.startButton.click();
    await flush();
    seconds(3);
    const report = ws()
      .json()
      .find((m) => m.type === "diag" && (m as { what?: string }).what === "mic");
    expect((report as { detail?: string } | undefined)?.detail).toMatch(/ link=socket$/);
  });

  it("opens a microphone that hears pure silence again, without the noise filter", async () => {
    const { layout, ws, open, micApi, micOptions, seconds } = setup();
    await open();
    layout.startButton.click();
    await flush();
    expect(micOptions).toEqual([{ denoise: true }]);
    micApi.health = () => ({
      frames: 312,
      peak: 0,
      speech: 0,
      audio: "running",
      filter: "suspended",
      track: "live",
    });
    seconds(3 + 10); // two looks: its audio is woken, nothing else yet
    await flush();
    expect(micApi.wake).toHaveBeenCalledTimes(2);
    expect(micOptions).toHaveLength(1);
    seconds(10); // the third look
    await flush();
    expect(micApi.destroy).toHaveBeenCalledOnce();
    expect(micOptions).toEqual([{ denoise: true }, { denoise: false }]);
    expect(
      ws()
        .json()
        .some((m) => m.type === "diag" && (m as { what?: string }).what === "mic.silent"),
    ).toBe(true);
    seconds(30); // still silent: it is not opened over and over
    await flush();
    expect(micOptions).toHaveLength(2);
  });

  it("says the connection is weak while a recording is long on its way", async () => {
    const { app, layout, ws, open, mic } = setup();
    await open();
    ws().server({ type: "ready", models: {}, opus: true });
    layout.startButton.click();
    await flush();
    vi.useFakeTimers();
    mic().onSpeechStart();
    mic().onSpeechRealStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    vi.advanceTimersByTime(1900);
    expect(app.store.current.slowLink).toBe(false);
    vi.advanceTimersByTime(200);
    // a few words in the status line, never a box over the lesson
    expect(app.store.current.slowLink).toBe(true);
    expect(app.store.current.error).toBeNull();
    expect(layout.status.textContent).toBe("Đường truyền chậm…");
    expect(layout.error.hidden).toBe(true);
    ws().server({ type: "utterance.received", utteranceId: "id-1", ok: true });
    expect(app.store.current.slowLink).toBe(false);
    expect(layout.status.textContent).not.toBe("Đường truyền chậm…");
  });

  it("asks for the paid relay only when the socket is slow and the direct path did not open", async () => {
    const createPeer = () => ({}) as RTCPeerConnection; // never opens here
    const { ws, open, mic, layout } = setup({ createPeer });
    await open();
    ws().server({ type: "ready", models: {}, opus: true });
    layout.startButton.click();
    await flush();
    vi.useFakeTimers();
    const relayAsks = () =>
      ws()
        .json()
        .filter((m) => m.type === "rtc.relay").length;
    mic().onSpeechStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    vi.advanceTimersByTime(1900);
    expect(relayAsks()).toBe(0); // not slow yet
    vi.advanceTimersByTime(200);
    expect(relayAsks()).toBe(1);
    ws().server({ type: "utterance.received", utteranceId: "id-1", ok: true });
    mic().onSpeechStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    vi.advanceTimersByTime(2100); // slow again: asked once per connection
    expect(relayAsks()).toBe(1);
  });

  it("sends finished utterances as binary frames", async () => {
    const { layout, ws, open, mic } = setup();
    await open();
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    mic().onSpeechRealStart();
    mic().onSpeechEnd(new Float32Array([0.1, 0.2]));
    const bin = ws().sent.find((d): d is ArrayBuffer => d instanceof ArrayBuffer);
    expect(bin).toBeDefined();
    expect(decodeBinary(bin as ArrayBuffer).header).toMatchObject({ utteranceId: "id-1" });
    expect(
      ws()
        .json()
        .some((m) => m.type === "speech.started"),
    ).toBe(true);
  });

  it("space bar forces the end of turn, D toggles metrics", async () => {
    const { app, layout, ws, open } = setup();
    await open();
    layout.startButton.click();
    await flush();
    document.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
    expect(ws().json().at(-1)).toEqual({ type: "turn.force_end" });
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "d" }));
    expect(app.store.current.showMetrics).toBe(true);
  });

  it("ends the lesson and pauses the mic when the server goes idle", async () => {
    const { app, layout, ws, open, micApi } = setup();
    await open();
    layout.startButton.click();
    await flush();
    layout.startButton.click();
    await flush();
    expect(ws().json().at(-1)).toEqual({ type: "lesson.end" });
    ws().server({ type: "state", state: "idle" });
    await flush();
    expect(app.store.current.lessonActive).toBe(false);
    expect(micApi.pause).toHaveBeenCalled();
  });

  it("ends the lesson here when the server does not answer the end (2026-12-05)", async () => {
    const { app, layout, ws, open } = setup();
    await open();
    layout.startButton.click();
    await flush();
    vi.useFakeTimers();
    layout.startButton.click();
    await vi.advanceTimersByTimeAsync(0);
    expect(ws().json().at(-1)).toEqual({ type: "lesson.end" });
    await vi.advanceTimersByTimeAsync(END_WAIT_MS - 100);
    expect(app.store.current.lessonActive).toBe(true);
    await vi.advanceTimersByTimeAsync(200);
    expect(app.store.current.lessonActive).toBe(false); // back to the home screen
    const diags = ws().json() as { type: string; what?: string }[];
    expect(diags.some((m) => m.type === "diag" && m.what === "end.local")).toBe(true);
  });

  it("opens the microphone again when it is taken away mid-sentence", async () => {
    const { app, layout, open, mic, micApi, micOptions } = setup();
    await open();
    layout.startButton.click();
    await flush();
    const opened = micOptions.length;
    mic().onSpeechStart(); // they start to speak ...
    const talking = () => (app as unknown as { learnerTalking: boolean }).learnerTalking;
    expect(talking()).toBe(true);
    mic().onTrackEnded?.(); // ... and the microphone is gone
    await flush();
    expect(talking()).toBe(false); // her answers are not cut as if they spoke over her
    expect(micApi.destroy).toHaveBeenCalled();
    expect(micOptions.length).toBe(opened + 1);
  });

  it("shows a Vietnamese error when the microphone is denied", async () => {
    const { app, layout, open, ws } = setup({ micFails: true });
    await open();
    layout.startButton.click();
    await flush();
    expect(app.store.current.error?.code).toBe("mic_denied");
    expect(
      ws()
        .json()
        .some((m) => m.type === "lesson.start"),
    ).toBe(false);
  });

  it("warns when echo cancellation is unavailable on speakers", async () => {
    const { app, layout, open } = setup({ aec: false });
    await open();
    layout.startButton.click();
    await flush();
    expect(app.store.current.error?.code).toBe("no_aec");
  });

  it("headphones toggle; a lesson busy on another device is undone and explained", async () => {
    const onBusy = vi.fn();
    const { app, layout, open, ws } = setup({ onBusy });
    await open();
    layout.headphones.checked = true;
    layout.headphones.dispatchEvent(new Event("change"));
    expect(app.store.current.headphones).toBe(true);
    layout.startButton.click();
    await flush();
    expect(app.store.current.lessonActive).toBe(true);
    ws().server({ type: "error", code: "lesson_busy", messageVi: "", recoverable: true });
    await flush();
    expect(app.store.current.lessonActive).toBe(false);
    expect(app.store.current.error).toBeNull(); // not shown as a broken call
    expect(onBusy).toHaveBeenCalledWith("lesson_busy", expect.stringContaining("thiết bị khác"));
    ws().server({ type: "error", code: "server_busy", messageVi: "Bận.", recoverable: true });
    expect(onBusy).toHaveBeenLastCalledWith("server_busy", "Bận.");
    expect(app.store.current.connection).toBe("connected"); // never "mất kết nối"
  });

  it("reconnects by itself after the connection drops (the phone's screen was locked)", async () => {
    vi.useFakeTimers();
    try {
      const { app, open, ws, sockets } = setup();
      await open();
      ws().onclose?.({ code: 1006 });
      expect(app.store.current.connection).toBe("connecting");
      await vi.advanceTimersByTimeAsync(600); // the first retry, through the real setTimeout
      expect(sockets).toHaveLength(2);
      const again = sockets[1] as FakeWs;
      again.readyState = 1;
      again.onopen?.();
      expect(app.store.current.connection).toBe("connected");
    } finally {
      vi.useRealTimers();
    }
  });

  it("a lesson cut by a drop asks for itself back and goes on", async () => {
    vi.useFakeTimers();
    try {
      const { app, layout, open, ws, sockets, micApi } = setup();
      await open();
      layout.startButton.click();
      await vi.advanceTimersByTimeAsync(0);
      expect(app.store.current.lessonActive).toBe(true);
      ws().onclose?.({ code: 1006 });
      expect(app.store.current).toMatchObject({ lessonActive: true, lessonInterrupted: true });
      expect(micApi.pause).toHaveBeenCalled(); // nobody hears them meanwhile
      await vi.advanceTimersByTimeAsync(600);
      const again = sockets[1] as FakeWs;
      again.readyState = 1;
      again.onopen?.();
      expect(again.json()[0]).toMatchObject({ type: "hello", resume: true });
      const starts = micApi.start.mock.calls.length;
      again.server({ type: "lesson.resumed", ok: true, awayS: 1 });
      await vi.advanceTimersByTimeAsync(0);
      expect(app.store.current).toMatchObject({ lessonActive: true, lessonInterrupted: false });
      expect(micApi.start.mock.calls.length).toBe(starts + 1); // listening again
    } finally {
      vi.useRealTimers();
    }
  });

  it("a lesson the server closed meanwhile ends here too, and says why", async () => {
    vi.useFakeTimers();
    try {
      const { app, layout, open, ws, sockets } = setup();
      await open();
      layout.startButton.click();
      await vi.advanceTimersByTimeAsync(0);
      ws().onclose?.({ code: 1006 });
      await vi.advanceTimersByTimeAsync(600);
      const again = sockets[1] as FakeWs;
      again.readyState = 1;
      again.onopen?.();
      again.server({ type: "state", state: "idle" });
      again.server({ type: "lesson.resumed", ok: false, awayS: 0 });
      await vi.advanceTimersByTimeAsync(0);
      expect(app.store.current.lessonActive).toBe(false);
      expect(app.store.current.error?.code).toBe("lesson_dropped");
    } finally {
      vi.useRealTimers();
    }
  });

  it("ending a lesson cut by a drop ends it here; a socket closed for good ends it at once", async () => {
    vi.useFakeTimers();
    try {
      const { app, layout, open, ws } = setup();
      await open();
      layout.startButton.click();
      await vi.advanceTimersByTimeAsync(0);
      ws().onclose?.({ code: 1006 });
      layout.startButton.click(); // "end", while nothing reaches the server
      (layout.root.querySelector("[data-testid=end-anyway]") as HTMLButtonElement | null)?.click();
      await vi.advanceTimersByTimeAsync(0);
      expect(app.store.current.lessonActive).toBe(false);
    } finally {
      vi.useRealTimers();
    }
    const again = setup();
    await again.open();
    again.layout.startButton.click();
    await flush();
    again.ws().onclose?.({ code: 4403 }); // refused for good: nothing will come back
    await flush();
    expect(again.app.store.current.lessonActive).toBe(false);
    expect(again.app.store.current.error?.code).toBe("lesson_dropped");
  });

  it("gives the dropped lesson up after the server's wait, if no connection came back", async () => {
    vi.useFakeTimers();
    try {
      const { app, layout, open, ws } = setup();
      await open();
      layout.startButton.click();
      await vi.advanceTimersByTimeAsync(0);
      ws().onclose?.({ code: 1006 });
      await vi.advanceTimersByTimeAsync(99_000);
      expect(app.store.current.lessonActive).toBe(true); // still waiting
      await vi.advanceTimersByTimeAsync(2_000);
      expect(app.store.current.lessonActive).toBe(false);
      expect(app.store.current.error?.code).toBe("lesson_dropped");
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the live connection only while a lesson can need it", async () => {
    vi.useFakeTimers();
    try {
      const { app, ws, open } = setup();
      await open();
      app.setVisible(false); // another page: no lesson running
      expect(app.store.current.connection).toBe("connected"); // a short visit keeps it
      vi.advanceTimersByTime(30_000);
      expect(app.store.current.connection).toBe("idle"); // closed quietly, nothing "lost"
      expect(ws().onmessage).toBeNull(); // the socket was let go
      app.wake(); // the phone is unlocked on the home page: nothing to reconnect
      expect(app.store.current.connection).toBe("idle");
      app.setVisible(true); // back to the call screen: connect again
      expect(app.store.current.connection).toBe("connecting");
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps trying, without an error box, when the server cannot be reached", async () => {
    vi.stubGlobal("WebSocket", FakeWs);
    const layout = buildLayout();
    const app = new App({
      layout,
      wsUrl: "ws://x/ws",
      fetchToken: async () => {
        throw new Error("down");
      },
      createSocket: () => new FakeWs() as unknown as WebSocket,
      createAudio: async () => new FakeOut(),
      createMic: async () => ({}) as MicVad,
      newId: () => "x",
      nowMs: () => 0,
    });
    await app.connect();
    expect(app.store.current.error).toBeNull(); // a phone waking up is not an error
    expect(app.store.current.connection).toBe("connecting"); // and it tries again
  });
});

function fakeAvatar(out: AudioOut) {
  const controls = {
    mood: vi.fn(),
    gesture: vi.fn(),
    listen: vi.fn(),
    think: vi.fn(),
    pause: vi.fn(),
    resume: vi.fn(),
  };
  const start = vi.fn(async () => undefined);
  const renewAudio = vi.fn();
  const handle = { out, controls, start, renewAudio } as unknown as AvatarHandle;
  return { handle, controls, start, renewAudio };
}

function fakeCameraHandle(): CameraHandle {
  return {
    capture: vi.fn(async () => ({
      jpeg: new Uint8Array([0xff, 0xd8, 0xff]).buffer,
      width: 448,
      height: 336,
      sceneChanged: false,
    })),
    onObservation: vi.fn(),
    stop: vi.fn(),
  };
}

describe("App inside the shell", () => {
  it("starts lessons for the chosen profile and reports the saved lesson", async () => {
    const onLessonSaved = vi.fn();
    const { app, ws, open } = setup({ onLessonSaved });
    await open();
    app.setProfile("p1");
    await app.startLesson();
    expect(ws().json().at(-2)).toEqual({ type: "lesson.start", avatar: "mao", profileId: "p1" });
    const sent = ws().json().length;
    await app.startLesson(); // already running: nothing more is sent
    expect(ws().json()).toHaveLength(sent);
    ws().server({ type: "lesson.saved", lessonId: "l42" });
    expect(onLessonSaved).toHaveBeenCalledWith("l42");
  });

  it("leaves the camera off until the learner turns it on", async () => {
    const camera = fakeCameraHandle();
    const { layout, open } = setup({ camera, cameraLeftOff: true });
    expect(layout.cameraToggle.checked).toBe(false);
    await open();
    layout.startButton.click();
    await flush();
    expect(camera.capture).not.toHaveBeenCalled(); // no photo, no face tracking: only talk
    layout.cameraToggle.checked = true; // they turn it on in mid-lesson
    layout.cameraToggle.dispatchEvent(new Event("change"));
    await flush();
    expect(camera.capture).toHaveBeenCalled();
  });

  it("turns the camera on by itself for a lesson that is played through it", async () => {
    const camera = fakeCameraHandle();
    const { app, layout, open } = setup({ camera, cameraLeftOff: true });
    await open();
    app.setProfile("p1");
    const kinds = CAMERA_MISSION_TYPES as Set<string>;
    kinds.add("show_and_tell");
    try {
      expect(needsCamera({ type: "role_play" })).toBe(false);
      await app.startLesson({ id: "m1", type: "show_and_tell", titleVi: "Khoe đồ", goalVi: "" });
      expect(layout.cameraToggle.checked).toBe(true);
      expect(camera.capture).toHaveBeenCalled();
    } finally {
      kinds.delete("show_and_tell");
    }
  });

  it("the mission card hides by itself once it has been read", async () => {
    const { app, open, layout, seconds } = setup();
    await open();
    app.setProfile("p1");
    await app.startLesson({ id: "m1", type: "role_play", titleVi: "Đi chợ", goalVi: "Hỏi giá" });
    expect(layout.missionCard.hidden).toBe(false);
    seconds(MISSION_CARD_S - 1);
    expect(layout.missionCard.hidden).toBe(false);
    seconds(1);
    expect(layout.missionCard.hidden).toBe(true);
  });

  it("a lesson with a mission sends it and shows the mission card until closed", async () => {
    const onReportReady = vi.fn();
    const { app, ws, open, layout } = setup({ onReportReady });
    await open();
    app.setProfile("p1");
    const mission = { id: "m1", type: "role_play", titleVi: "Đi chợ", goalVi: "Mục tiêu: hỏi giá" };
    await app.startLesson(mission);
    expect(ws().json().at(-2)).toEqual({
      type: "lesson.start",
      avatar: "mao",
      profileId: "p1",
      missionId: "m1",
    });
    expect(layout.missionCard.hidden).toBe(false);
    expect(layout.missionTitle.textContent).toBe("Đóng vai: Đi chợ");
    expect(layout.missionGoal.textContent).toBe("Mục tiêu: hỏi giá");
    layout.missionClose.click();
    expect(layout.missionCard.hidden).toBe(true);
    ws().server({ type: "lesson.report_ready", lessonId: "l7" });
    expect(onReportReady).toHaveBeenCalledWith("l7");
    // the next lesson started from the call screen itself is a plain one
    ws().server({ type: "state", state: "idle" });
    app.store.dispatch({ type: "lesson", active: false });
    await app.toggleLesson();
    expect(ws().json().at(-2)).toEqual({ type: "lesson.start", avatar: "mao", profileId: "p1" });
  });

  it("shows progress, offers the hint on the call screen, and asks before ending early", async () => {
    const onExit = vi.fn();
    const { app, ws, open, layout } = setup({ onExit });
    await open();
    expect(layout.exitButton.hidden).toBe(false);
    layout.exitButton.click();
    expect(onExit).toHaveBeenCalledOnce();
    app.setProfile("p1");
    await app.startLesson();
    expect(layout.exitButton.hidden).toBe(true);
    expect(layout.progress.hidden).toBe(false);
    ws().server({ type: "state", state: "listening" });
    expect(layout.hintFab.hidden).toBe(false); // the chat is closed: the hint is still there
    layout.hintFab.click();
    expect(ws().json().at(-1)).toEqual({ type: "hint.request" });
    ws().server({ type: "stt.result", utteranceId: "u", text: "Hello", language: "en", words: [] });
    ws().server({ type: "turn.end", turnId: 2, interrupted: false });
    expect(app.counts().turns).toBe(1);
    expect(layout.progressDetail.textContent).toBe("1/5 lượt nói");
    layout.startButton.click(); // too early: a question, nothing sent yet
    await flush();
    expect(ws().json().at(-1)).toEqual({ type: "hint.request" });
    (layout.root.querySelector("[data-testid=end-anyway]") as HTMLButtonElement).click();
    expect(ws().json().at(-1)).toEqual({ type: "lesson.end" });
  });

  it("an exam keeps the chat closed and the hints off, and gives both back afterwards", async () => {
    const { app, ws, open, layout } = setup();
    await open();
    app.setProfile("p1");
    layout.chatToggle.click(); // this learner likes the transcript open
    expect(layout.root.dataset.chat).toBe("open");
    const exam = { id: "x1", type: "shadowing", titleVi: "Kiểm tra lên B1: Phát âm", goalVi: "" };
    await app.startLesson({ ...exam, exam: true });
    const chats = () =>
      ws()
        .json()
        .filter((m) => m.type === "ui.chat");
    // locked before the first word: the server never hears that the chat was open
    expect(chats()).toEqual([{ type: "ui.chat", open: false }]);
    expect(layout.root.dataset.chat).toBe("closed");
    expect(layout.root.dataset.exam).toBe("true");
    expect(layout.examBadge.hidden).toBe(false);
    expect(layout.examBadge.textContent).toBe("Bài kiểm tra");
    expect(layout.chatToggle.disabled).toBe(true);
    expect(layout.missionTitle.textContent).toBe("Kiểm tra lên B1: Phát âm");
    ws().server({ type: "lesson.info", exam: true, missionType: "shadowing", turns: 0, rounds: 8 });
    ws().server({ type: "state", state: "listening" }); // their turn: still no hint to ask for
    expect([layout.hintFab.hidden, layout.hintFab.disabled]).toEqual([true, true]);
    expect([layout.hintButton.hidden, layout.hintButton.disabled]).toEqual([true, true]);
    const sent = ws().json().length;
    layout.hintFab.click();
    layout.hintButton.click();
    layout.chatToggle.click();
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "c" }));
    expect(ws().json()).toHaveLength(sent); // nothing was asked, nothing was opened
    expect(layout.root.dataset.chat).toBe("closed");
    expect(layout.headCue.hidden).toBe(false); // the cloud names a state, never the test's words
    // the exam's own rounds are the goal: ending now asks first, in the exam's words
    expect(layout.progressDetail.textContent).toBe("0/8 vòng");
    layout.startButton.click();
    await flush();
    expect(layout.root.querySelector(".end-confirm strong")?.textContent).toBe(
      "Bài kiểm tra chưa xong",
    );
    expect(layout.root.querySelector(".end-confirm")?.textContent).toContain("còn 8 vòng");
    (layout.root.querySelector("[data-testid=end-anyway]") as HTMLButtonElement).click();
    ws().server({ type: "state", state: "idle" });
    await flush();
    expect(app.store.current.lessonActive).toBe(false);
    expect(layout.root.dataset.exam).toBe("false");
    expect(layout.examBadge.hidden).toBe(true);
    expect(layout.chatToggle.disabled).toBe(false);
    expect(layout.root.dataset.chat).toBe("open"); // their own setting is back
  });

  it("the server can declare an exam the screen did not know about, and what a mission asks", async () => {
    const { app, ws, open, layout } = setup();
    await open();
    app.setProfile("p1");
    layout.chatToggle.click();
    const mission = { id: "m1", type: "free_talk", titleVi: "Cuối tuần", goalVi: "" };
    await app.startLesson(mission);
    expect(layout.root.dataset.chat).toBe("open");
    ws().server({
      type: "lesson.info",
      exam: false,
      missionType: "free_talk",
      turns: 8,
      rounds: 0,
    });
    expect(layout.progressDetail.textContent).toBe("0/8 lượt nói"); // what this mission asks
    expect(layout.examBadge.hidden).toBe(true);
    ws().server({ type: "lesson.info", exam: true, missionType: "free_talk", turns: 8, rounds: 0 });
    expect(layout.root.dataset.chat).toBe("closed");
    expect(ws().json().at(-1)).toEqual({ type: "ui.chat", open: false });
    expect(layout.examBadge.hidden).toBe(false);
    ws().server({ type: "state", state: "listening" });
    expect(layout.hintFab.hidden).toBe(true);
    // the next plain lesson has neither the lock nor the mission's goal
    ws().server({ type: "state", state: "idle" });
    await flush();
    await app.startLesson();
    expect(layout.examBadge.hidden).toBe(true);
    expect(layout.progressDetail.textContent).toBe("0/5 lượt nói");
    ws().server({ type: "state", state: "listening" });
    expect(layout.hintFab.hidden).toBe(false);
  });

  it("a conversation mission shows the server's count and asks before it is left too early", async () => {
    const { app, ws, open, layout } = setup();
    await open();
    app.setProfile("p1");
    await app.startLesson({ id: "m1", type: "free_talk", titleVi: "Cuối tuần", goalVi: "" });
    ws().server({
      type: "lesson.info",
      exam: false,
      missionType: "free_talk",
      turns: 1,
      rounds: 0,
    });
    ws().server({
      type: "stt.result",
      utteranceId: "u1",
      text: "I played.",
      language: "en",
      words: [],
    });
    ws().server({ type: "turn.end", turnId: 2, interrupted: false });
    ws().server({
      type: "talk.progress",
      share: 34,
      needShare: 35,
      reached: false,
      missingVi: "bạn nói 34% thời gian (cần 35%)",
    });
    // the one turn asked for is said, and still the mission would not pass
    expect(layout.progressDetail.textContent).toBe("1/1 lượt · nói 34% (cần 35%)");
    await app.toggleLesson();
    expect(layout.root.querySelector(".end-confirm")?.textContent).toContain(
      "Còn thiếu: bạn nói 34% thời gian (cần 35%).",
    );
    (layout.root.querySelector("[data-testid=keep-learning]") as HTMLButtonElement).click();
    ws().server({ type: "talk.progress", share: 36, needShare: 35, reached: true, missingVi: "" });
    expect(layout.progressDetail.textContent).toBe("Đã đạt chuẩn");
    await app.toggleLesson();
    expect(layout.root.querySelector(".end-confirm")).toBeNull();
    expect(ws().json().at(-1)).toEqual({ type: "lesson.end" });
  });

  it("ignores the call's keyboard shortcuts while another page is open", async () => {
    const { app, layout, open } = setup();
    await open();
    app.setVisible(false);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "c" }));
    expect(layout.root.dataset.chat).toBe("closed");
    app.setVisible(true);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "c" }));
    expect(layout.root.dataset.chat).toBe("open");
    const select = document.createElement("select");
    document.body.append(select);
    select.dispatchEvent(new KeyboardEvent("keydown", { key: "c", bubbles: true }));
    expect(layout.root.dataset.chat).toBe("open"); // typing in a form field is not a shortcut
  });
});

describe("App with avatar and camera", () => {
  it("makes her audio anew for each lesson once the microphone is open again", async () => {
    // a lesson's end closes the microphone and the phone leaves call mode; audio made during the
    // last call then came out of the phone's speaker, not the earphones (2026-12-03)
    const avatar = fakeAvatar(new FakeOut());
    const { layout, ws, open, micApi } = setup({ avatar: avatar.handle });
    await open();
    layout.startButton.click();
    await flush();
    expect(avatar.renewAudio).not.toHaveBeenCalled(); // the first lesson makes it fresh anyway
    ws().server({ type: "state", state: "idle" });
    await flush();
    const startsBefore = micApi.start.mock.calls.length;
    layout.startButton.click(); // the next lesson
    await flush();
    expect(avatar.renewAudio).toHaveBeenCalledOnce();
    expect(avatar.start).toHaveBeenCalledTimes(2);
    // anew only after the microphone opened (call mode first, then her audio)
    const micStarted = micApi.start.mock.invocationCallOrder[startsBefore] ?? Infinity;
    expect(avatar.renewAudio.mock.invocationCallOrder[0]).toBeGreaterThan(micStarted);
  });

  it("plays through the avatar and forwards mood, gesture and eye contact", async () => {
    const avatarOut = new FakeOut();
    const avatar = fakeAvatar(avatarOut);
    const { layout, ws, open, mic } = setup({ avatar: avatar.handle });
    await flush();
    expect(layout.root.classList.contains("has-avatar")).toBe(true);
    await open();
    layout.startButton.click();
    await flush();
    expect(avatar.start).toHaveBeenCalledOnce();
    ws().server({ type: "avatar.mood", name: "happy" });
    ws().server({ type: "avatar.gesture", name: "thumbup" });
    expect(avatar.controls.mood).toHaveBeenCalledWith("happy");
    expect(avatar.controls.gesture).toHaveBeenCalledWith("thumbup");
    // a gesture tied to a segment waits until that segment is heard
    ws().server({
      type: "speech.segment",
      turnId: 1,
      segmentId: 0,
      lang: "en",
      text: "Here is a tip.",
      gesture: "index",
    });
    expect(avatar.controls.gesture).not.toHaveBeenCalledWith("index");
    const frame = encodeBinary(
      { type: "speech.audio", turnId: 1, segmentId: 0, seq: 0, sampleRate: 24000, last: true },
      new Int16Array(4).buffer,
    );
    ws().onmessage?.({ data: frame });
    expect(avatarOut.ended).toHaveLength(1);
    // her words started: the gesture is held about as long as they take
    expect(avatar.controls.gesture).toHaveBeenCalledWith("index", expect.any(Number));
    mic().onSpeechStart(); // she is still talking: that sound may be her own echo
    expect(avatar.controls.listen).not.toHaveBeenCalledWith(true);
    ws().server({ type: "barge.confirm", turnId: 7 }); // another turn: ignored
    expect(
      ws()
        .json()
        .some((m) => m.type === "barge_in"),
    ).toBe(false);
    ws().server({ type: "barge.confirm", turnId: 1 }); // real words over her: she stops
    expect(
      ws()
        .json()
        .some((m) => m.type === "barge_in"),
    ).toBe(true);
    avatarOut.ended[0]?.();
    mic().onSpeechStart();
    expect(avatar.controls.listen).toHaveBeenCalledWith(true);
    mic().onSpeechEnd(new Float32Array([0.1]));
    expect(avatar.controls.listen).toHaveBeenLastCalledWith(false);
  });

  it("her feeling and gesture go with the words: shown when each sentence is heard", async () => {
    const avatarOut = new FakeOut();
    const avatar = fakeAvatar(avatarOut);
    const { layout, ws, open } = setup({ avatar: avatar.handle });
    await flush();
    await open();
    layout.startButton.click();
    await flush();
    const segment = (segmentId: number, text: string, tags: Record<string, string> = {}) =>
      ws().server({ type: "speech.segment", turnId: 1, segmentId, lang: "en", text, ...tags });
    const heard = (segmentId: number) =>
      ws().onmessage?.({
        data: encodeBinary(
          { type: "speech.audio", turnId: 1, segmentId, seq: 0, sampleRate: 24000, last: true },
          new Int16Array(4).buffer,
        ),
      });
    // Claude writes faster than she speaks: three sentences arrive at once
    segment(0, "Well done!"); // no tags: the words themselves call for praise
    segment(1, "Oh no, that is a pity.", { mood: "sad" });
    segment(2, "I live in Da Nang."); // plain talk: nothing new
    expect(avatar.controls.mood).not.toHaveBeenCalled();
    expect(avatar.controls.gesture).not.toHaveBeenCalled();
    heard(0);
    expect(avatar.controls.mood).toHaveBeenLastCalledWith("happy");
    expect(avatar.controls.gesture).toHaveBeenLastCalledWith("thumbup", expect.any(Number));
    expect(avatar.controls.mood).not.toHaveBeenCalledWith("sad"); // not before its sentence
    avatarOut.ended[0]?.();
    heard(1);
    expect(avatar.controls.mood).toHaveBeenLastCalledWith("sad");
    avatarOut.ended[1]?.();
    heard(2);
    // plain talk after a written feeling keeps it (the tag was for the turn), with no new gesture
    expect(avatar.controls.mood).toHaveBeenLastCalledWith("sad");
    expect(avatar.controls.gesture).toHaveBeenCalledTimes(1);
  });

  it("looks away while she works out her answer, and listens while the learner talks", async () => {
    const avatar = fakeAvatar(new FakeOut());
    const { layout, ws, open, mic } = setup({ avatar: avatar.handle });
    await flush();
    await open();
    layout.startButton.click();
    await flush();
    mic().onSpeechStart();
    expect(avatar.controls.listen).toHaveBeenLastCalledWith(true);
    expect(avatar.controls.think).toHaveBeenLastCalledWith(false);
    mic().onSpeechEnd(new Float32Array([0.1]));
    expect(avatar.controls.listen).toHaveBeenLastCalledWith(false);
    ws().server({ type: "state", state: "thinking" });
    expect(avatar.controls.think).toHaveBeenLastCalledWith(true);
    ws().server({ type: "state", state: "speaking" });
    expect(avatar.controls.think).toHaveBeenLastCalledWith(false);
  });

  it("shows how a practice sentence sounded, and no second card for the same repeat", async () => {
    const { layout, ws, open } = setup({});
    await open();
    layout.startButton.click();
    await flush();
    const pron = {
      type: "pron.result",
      text: "I think so.",
      percent: 79,
      words: [{ word: "think", score: 0.75, phones: [{ ipa: "θ", score: 0.02, heard: "t" }] }],
      tip: { word: "think", ipa: "θ", heard: "t", kind: "swap", tipVi: "Đặt lưỡi giữa hai răng." },
    };
    ws().server(pron);
    const card = layout.root.querySelector('[data-testid="pron-card"]');
    expect(card?.textContent).toContain("think");
    expect(card?.textContent).toContain("Đặt lưỡi giữa hai răng.");
    // the shadowing round for the same repeat still counts, but does not cover the tip
    const round = {
      type: "round.result",
      kind: "shadow",
      item: "I think so.",
      points: 8,
      maxPoints: 10,
    };
    ws().server({ ...round, percent: 79 });
    expect(layout.root.querySelector('[data-testid="pron-card"]')).not.toBeNull();
    expect(layout.captions.querySelector('[data-testid="round-score"]')).toBeNull();
    // another kind of round is noted in the chat, never as a card over the call
    ws().server({ ...round, kind: "quick" });
    expect(layout.captions.querySelector('[data-testid="round-score"]')).not.toBeNull();
    expect(layout.root.querySelector(".round-card")).toBeNull();
  });

  it("opening the chat shows its last message, not where it was left", async () => {
    const { layout, ws, open } = setup();
    await open();
    layout.startButton.click();
    await flush();
    ws().server({
      type: "stt.result",
      utteranceId: "u1",
      text: "Hello",
      language: "en",
      words: [],
    });
    Object.defineProperty(layout.captions, "scrollHeight", { value: 900, configurable: true });
    const wasOpen = layout.root.dataset.chat === "open";
    if (wasOpen) layout.chatToggle.click(); // closed first, whatever the stored choice was
    layout.captions.scrollTop = 0;
    layout.chatToggle.click();
    expect(layout.root.dataset.chat).toBe("open");
    expect(layout.captions.scrollTop).toBe(900);
  });

  it("tells the server whenever the conversation panel opens or closes", async () => {
    const { layout, ws, open } = setup({});
    await open();
    layout.startButton.click();
    await flush();
    ws().server({ type: "state", state: "listening" });
    const chats = () =>
      ws()
        .json()
        .filter((m) => m.type === "ui.chat");
    expect(chats()).toEqual([{ type: "ui.chat", open: false }]);
    layout.chatToggle.click(); // the learner opens the transcript
    expect(chats().at(-1)).toEqual({ type: "ui.chat", open: true });
    layout.chatToggle.click();
    expect(chats().at(-1)).toEqual({ type: "ui.chat", open: false });
    expect(chats()).toHaveLength(3);
  });

  it("falls back to plain audio when the avatar cannot load", async () => {
    const { app, layout, open } = setup({ avatar: "fails" });
    await flush();
    expect(app.store.current.error?.code).toBe("avatar_failed");
    expect(layout.root.classList.contains("has-avatar")).toBe(false);
    await open();
    layout.startButton.click();
    await flush();
    expect(app.store.current.lessonActive).toBe(true);
  });

  it("sends a first frame before lesson.start, frames with utterances and on request", async () => {
    const camera = fakeCameraHandle();
    const { layout, ws, open, mic } = setup({ camera });
    await open();
    layout.startButton.click();
    await flush();
    const order = ws().sent.map((d) =>
      typeof d === "string"
        ? JSON.parse(d).type
        : (decodeBinary(d).header as { type: string }).type,
    );
    expect(order.indexOf("vision.frame")).toBeLessThan(order.indexOf("lesson.start"));
    expect(layout.cameraVideo.hidden).toBe(false);

    mic().onSpeechEnd(new Float32Array([0.1]));
    await flush();
    ws().server({ type: "vision.request" });
    await flush();
    const frames = ws().sent.filter(
      (d) =>
        d instanceof ArrayBuffer &&
        (decodeBinary(d).header as { type: string }).type === "vision.frame",
    );
    expect(frames).toHaveLength(3);

    layout.cameraToggle.checked = false;
    layout.cameraToggle.dispatchEvent(new Event("change"));
    expect(camera.stop).toHaveBeenCalled();
    expect(layout.cameraVideo.hidden).toBe(true);
  });

  it("keeps teaching when the camera is denied", async () => {
    const { app, layout, ws, open } = setup({ camera: "denied" });
    await open();
    layout.startButton.click();
    await flush();
    expect(app.store.current.lessonActive).toBe(true);
    expect(app.store.current.error?.code).toBe("camera_denied");
    expect(ws().json().at(-2)).toEqual({ type: "lesson.start", avatar: "mao" });
    // the panel is closed by default: the server is told, so listening counts in full
    expect(ws().json().at(-1)).toEqual({ type: "ui.chat", open: false });
  });

  it("turns the camera off when the lesson ends", async () => {
    const camera = fakeCameraHandle();
    const { layout, ws, open } = setup({ camera });
    await open();
    layout.startButton.click();
    await flush();
    ws().server({ type: "state", state: "idle" });
    await flush();
    expect(camera.stop).toHaveBeenCalled();
  });
});
