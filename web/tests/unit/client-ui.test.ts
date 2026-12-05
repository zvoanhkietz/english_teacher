import { describe, expect, it, vi } from "vitest";
import { encodeBinary } from "../../src/protocol";
import { initialState, type UiState } from "../../src/state/store";
import {
  renderCaptions,
  renderCorrections,
  renderLevel,
  renderMetrics,
} from "../../src/ui/captions";
import { buildLayout } from "../../src/ui/layout";
import { renderStatus, statusShown, statusText } from "../../src/ui/status-bar";
import {
  DEAD_CLOSE,
  NOT_NEEDED,
  SILENT_MS,
  type SocketHandlers,
  TutorSocket,
} from "../../src/ws/client";
import type { DirectChannel } from "../../src/ws/direct-link";

class FakeWs {
  static OPEN = 1;
  readyState = 0;
  binaryType = "";
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  send(data: unknown): void {
    this.sent.push(data);
  }
  /** The codes this socket was closed with by the app (what the server is told). */
  closedWith: (number | undefined)[] = [];
  close(code?: number): void {
    this.closedWith.push(code);
    this.onclose?.({ code: 1000 });
  }
  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }
}

function socketSetup(direct?: DirectChannel, clock = { ms: 0 }) {
  vi.stubGlobal("WebSocket", FakeWs);
  const sockets: FakeWs[] = [];
  const scheduled: (() => void)[] = [];
  const handlers: SocketHandlers = {
    onOpen: vi.fn(),
    onClose: vi.fn(),
    onJson: vi.fn(),
    onAudio: vi.fn(),
    onBadMessage: vi.fn(),
  };
  const socket = new TutorSocket("ws://x/ws", handlers, {
    createSocket: () => {
      const ws = new FakeWs();
      sockets.push(ws);
      return ws as unknown as WebSocket;
    },
    fetchToken: async () => "tok",
    schedule: (fn) => scheduled.push(fn),
    direct,
    now: () => clock.ms,
  });
  return { socket, sockets, scheduled, handlers };
}

/** A direct path that is open or not, and remembers what it was given. */
function fakeDirect(open: boolean) {
  const texts: string[] = [];
  const frames: ArrayBuffer[] = [];
  const direct = {
    open,
    closed: 0,
    sendText(text: string): boolean {
      if (!this.open) return false;
      texts.push(text);
      return true;
    },
    sendFrame(frame: ArrayBuffer): boolean {
      if (!this.open) return false;
      frames.push(frame);
      return true;
    },
    close(): void {
      this.closed += 1;
      this.open = false;
    },
  };
  return { direct, texts, frames };
}

describe("TutorSocket", () => {
  it("sends hello with the token on open and routes messages", async () => {
    const { socket, sockets, handlers } = socketSetup();
    await socket.connect(true);
    const ws = sockets[0] as FakeWs;
    ws.open();
    expect(JSON.parse(ws.sent[0] as string)).toEqual({
      type: "hello",
      clientVersion: "1",
      token: "tok",
      headphones: true,
      direct: false, // no direct path in this browser
      resume: false, // no lesson cut by a drop
    });
    ws.onmessage?.({ data: '{"type":"turn.pending"}' });
    expect(handlers.onJson).toHaveBeenCalledWith({ type: "turn.pending" });
    ws.onmessage?.({ data: "{bad" });
    ws.onmessage?.({ data: new ArrayBuffer(1) });
    expect(handlers.onBadMessage).toHaveBeenCalledTimes(2);
    const frame = encodeBinary(
      { type: "speech.audio", turnId: 1, segmentId: 0, seq: 0, sampleRate: 24000, last: true },
      new Int16Array(2).buffer,
    );
    ws.onmessage?.({ data: frame });
    expect(handlers.onAudio).toHaveBeenCalledOnce();
    socket.sendBinary(new ArrayBuffer(4));
    expect(ws.sent).toHaveLength(2);
  });

  it("sends by the direct path while it is open, except what sets the connection up", async () => {
    const { direct, texts, frames } = fakeDirect(true);
    const { socket, sockets } = socketSetup(direct);
    await socket.connect(false);
    const ws = sockets[0] as FakeWs;
    ws.open();
    expect(JSON.parse(ws.sent[0] as string)).toMatchObject({ type: "hello", direct: true });
    expect(texts).toEqual([]); // the hello never goes by the direct path
    socket.sendJson({ type: "rtc.answer", sdp: "v=0" });
    expect(ws.sent).toHaveLength(2);
    socket.sendJson({ type: "speech.started" });
    socket.sendBinary(new ArrayBuffer(4));
    expect(texts).toEqual(['{"type":"speech.started"}']);
    expect(frames).toHaveLength(1);
    expect(ws.sent).toHaveLength(2); // nothing more on the socket
  });

  it("sends on the socket while the direct path is not open, and closes it with the socket", async () => {
    const { direct, texts } = fakeDirect(false);
    const { socket, sockets } = socketSetup(direct);
    await socket.connect(false);
    const ws = sockets[0] as FakeWs;
    ws.open();
    socket.sendJson({ type: "speech.started" });
    socket.sendBinary(new ArrayBuffer(4));
    expect(texts).toEqual([]);
    expect(ws.sent).toHaveLength(3);
    ws.close();
    expect(direct.closed).toBeGreaterThan(0);
  });

  it("does not send before open", async () => {
    const { socket, sockets } = socketSetup();
    await socket.connect(false);
    socket.sendJson({ type: "lesson.start" });
    expect(sockets[0]?.sent).toEqual([]);
  });

  it("reconnects after an unexpected close but not after a refusal or close()", async () => {
    const { socket, sockets, scheduled, handlers } = socketSetup();
    await socket.connect(false);
    sockets[0]?.open();
    scheduled.length = 0; // the time limits of the first attempt
    sockets[0]?.onclose?.({ code: 1006 });
    expect(handlers.onClose).toHaveBeenLastCalledWith(1006, true);
    scheduled.pop()?.(); // the retry
    await Promise.resolve();
    await Promise.resolve();
    expect(sockets).toHaveLength(2);
    sockets[1]?.open();
    scheduled.length = 0;
    sockets[1]?.onclose?.({ code: 4403 });
    expect(handlers.onClose).toHaveBeenLastCalledWith(4403, false);
    expect(scheduled).toHaveLength(0);
    await socket.connect(false);
    const calls = vi.mocked(handlers.onClose).mock.calls.length;
    socket.close(); // not needed any more: quiet, no "connection lost"
    expect(handlers.onClose).toHaveBeenCalledTimes(calls);
    expect(sockets.at(-1)?.closedWith.at(-1)).toBe(NOT_NEEDED); // a normal close, on purpose
    expect(socket.isConnecting).toBe(false);
  });

  it("gives up on a socket stuck opening and tries again (a phone just unlocked)", async () => {
    const { socket, sockets, scheduled, handlers } = socketSetup();
    await socket.connect(false);
    expect(sockets[0]?.readyState).toBe(0); // still opening
    const openLimit = scheduled[1];
    openLimit?.(); // ten seconds later
    expect(handlers.onClose).toHaveBeenLastCalledWith(1006, true);
    sockets[0]?.onclose?.({ code: 1006 }); // its late close is ignored
    expect(handlers.onClose).toHaveBeenCalledOnce();
    scheduled.pop()?.();
    await Promise.resolve();
    await Promise.resolve();
    expect(sockets).toHaveLength(2);
  });

  it("a stuck token request also gives up, and the retry still happens", async () => {
    vi.stubGlobal("WebSocket", FakeWs);
    const scheduled: (() => void)[] = [];
    const onClose = vi.fn();
    const socket = new TutorSocket(
      "ws://x/ws",
      { onOpen: vi.fn(), onClose, onJson: vi.fn(), onAudio: vi.fn(), onBadMessage: vi.fn() },
      {
        createSocket: () => new FakeWs() as unknown as WebSocket,
        fetchToken: () => new Promise<string>(() => undefined), // never answers
        schedule: (fn) => scheduled.push(fn),
      },
    );
    const started = socket.start(false);
    scheduled[0]?.(); // eight seconds later
    await started;
    expect(onClose).toHaveBeenCalledWith(1006, true);
  });

  it("answers pings, and gives up a socket that stopped bringing anything", async () => {
    const clock = { ms: 0 };
    const { socket, sockets, scheduled, handlers } = socketSetup(undefined, clock);
    await socket.connect(false);
    const ws = sockets[0] as FakeWs;
    ws.open();
    scheduled.length = 0; // the time limits of opening
    ws.onmessage?.({ data: '{"type":"ping"}' });
    expect(ws.sent.at(-1)).toBe('{"type":"pong"}');
    expect(handlers.onJson).not.toHaveBeenCalled(); // pings stay inside the socket
    expect(scheduled).toHaveLength(1); // pinged: from now on it is watched

    // heard within the time: watched on
    clock.ms += SILENT_MS - 1000;
    ws.onmessage?.({ data: '{"type":"turn.pending"}' });
    scheduled.shift()?.();
    expect(scheduled).toHaveLength(1);

    // then nothing at all, though the socket never closed
    clock.ms += SILENT_MS + 1000;
    scheduled.shift()?.(); // looks once more a moment later
    expect(handlers.onClose).not.toHaveBeenCalled();
    scheduled.shift()?.();
    expect(handlers.onClose).toHaveBeenLastCalledWith(1006, true);
    expect(ws.closedWith.at(-1)).toBe(DEAD_CLOSE); // the server is told: a drop, not a goodbye
    scheduled.pop()?.(); // the retry
    await Promise.resolve();
    await Promise.resolve();
    expect(sockets).toHaveLength(2);
  });

  it("a page thawed late is not taken for a dead socket when its messages come after all", async () => {
    const clock = { ms: 0 };
    const { socket, sockets, scheduled, handlers } = socketSetup(undefined, clock);
    await socket.connect(false);
    const ws = sockets[0] as FakeWs;
    ws.open();
    scheduled.length = 0;
    ws.onmessage?.({ data: '{"type":"ping"}' });
    clock.ms += 60_000; // the page slept
    scheduled.shift()?.();
    ws.onmessage?.({ data: '{"type":"ping"}' }); // what waited arrives
    scheduled.shift()?.();
    expect(handlers.onClose).not.toHaveBeenCalled();
    expect(scheduled).toHaveLength(1); // watched on
  });

  it("a server that never pings is never judged by silence", async () => {
    const { socket, sockets, scheduled } = socketSetup();
    await socket.connect(false);
    sockets[0]?.open();
    scheduled.length = 0;
    sockets[0]?.onmessage?.({ data: '{"type":"turn.pending"}' });
    expect(scheduled).toHaveLength(0);
  });

  it("wakes up at once when the page comes back, instead of waiting for the next retry", async () => {
    const { socket, sockets, scheduled } = socketSetup();
    await socket.connect(false);
    sockets[0]?.open();
    sockets[0]?.onclose?.({ code: 1006 }); // the screen locked
    const staleRetry = scheduled.pop();
    socket.wake();
    await Promise.resolve();
    await Promise.resolve();
    expect(sockets).toHaveLength(2);
    staleRetry?.(); // the old retry fires later: it is ignored
    await Promise.resolve();
    expect(sockets).toHaveLength(2);
    sockets[1]?.open();
    socket.wake(); // connected: nothing to do
    expect(sockets).toHaveLength(2);
  });
});

describe("rendering", () => {
  const state = (patch: Partial<UiState>): UiState => ({ ...initialState, ...patch });

  it("never interprets model text as HTML", () => {
    const root = document.createElement("div");
    renderCaptions(root, [{ id: "t", who: "teacher", lang: "en", text: "<img src=x onerror=1>" }]);
    expect(root.querySelector("img")).toBeNull();
    expect(root.textContent).toContain("<img src=x onerror=1>");
  });

  it("highlights the main request in Emma's bubble, also as the bubble grows", () => {
    const root = document.createElement("div");
    renderCaptions(root, [{ id: "t-5-en", who: "teacher", lang: "en", text: "Oh no." }]);
    expect(root.querySelector(".ask")).toBeNull();
    const text = "Oh no. Where did he <go>?";
    renderCaptions(root, [
      { id: "t-5-en", who: "teacher", lang: "en", text, ask: "Where did he <go>?" },
    ]);
    expect(root.querySelector("strong.ask")?.textContent).toBe("Where did he <go>?");
    expect(root.querySelector(".caption .text")?.textContent).toBe(text);
    expect(root.querySelector("go")).toBeNull();
  });

  it("labels Emma's Vietnamese explanation as its own bubble", () => {
    const root = document.createElement("div");
    renderCaptions(root, [
      { id: "t-1-en", who: "teacher", lang: "en", text: "Say it like this." },
      { id: "t-1-vi", who: "teacher", lang: "vi", text: "Bạn đọc lại nhé." },
    ]);
    const labels = [...root.querySelectorAll(".who")].map((n) => n.textContent);
    expect(labels).toEqual(["Emma", "Emma · Tiếng Việt"]);
    expect(root.querySelector(".caption.lang-vi")).not.toBeNull();
  });

  it("renders correction cards and empty state", () => {
    const root = document.createElement("div");
    renderCorrections(root, []);
    expect(root.textContent).toContain("Lỗi được sửa");
    renderCorrections(root, [
      { id: 1, kind: "grammar", said: "I go", better: "I went", whyVi: "quá khứ" },
    ]);
    expect(root.textContent).toContain("ngữ pháp");
    expect(root.textContent).toContain("I went");
  });

  it("does not cross out a word that was right but said with a wrong sound", () => {
    const root = document.createElement("div");
    renderCorrections(root, [
      { id: 1, kind: "pronunciation", said: "coding", better: "Coding.", whyVi: "âm /ɪ/" },
    ]);
    const said = root.querySelector(".said") as HTMLElement;
    expect(said.classList.contains("same")).toBe(true);
    expect(said.textContent).toBe("Bạn dùng đúng từ, chỉ cần đọc cho chuẩn:");
    expect(root.textContent).not.toContain("✗");
  });

  it("renders level and metrics", () => {
    const level = document.createElement("div");
    renderLevel(level, null);
    expect(level.textContent).toBe("…");
    renderLevel(level, { cefr: "A2", confidence: 0.5 });
    expect(level.textContent).toBe("Fledgling · A2");
    const metrics = document.createElement("div");
    renderMetrics(metrics, state({ showMetrics: true, lastE2eMs: 900, e2eHistory: [900, 1100] }));
    expect(metrics.hidden).toBe(false);
    expect(metrics.textContent).toContain("p50: 1000 ms");
  });

  it("status text reflects connection, pending and phase", () => {
    expect(statusText(state({ connection: "connecting" }))).toContain("kết nối");
    expect(statusText(state({ connection: "disconnected" }))).toContain("Mất kết nối");
    expect(statusText(state({ connection: "connected", pending: true }))).toContain(
      "chờ bạn nói tiếp",
    );
    expect(
      statusText(state({ connection: "connected", lessonActive: true, phase: "speaking" })),
    ).toBe("Đang nói");
    expect(statusText(state({ connection: "connected" }))).toBe("Chưa bắt đầu");
    // a slow connection is said in a few words while Emma listens, not while she talks
    const lesson = { connection: "connected", lessonActive: true, slowLink: true } as const;
    expect(statusText(state({ ...lesson, phase: "listening" }))).toBe("Đường truyền chậm…");
    expect(statusText(state({ ...lesson, phase: "speaking" }))).toBe("Đang nói");
    // shown for the slow line, the pill says that, not what the cloud already says (2026-12-03)
    for (const wait of [{ pending: true }, { holding: true }]) {
      const s = state({ ...lesson, ...wait, phase: "listening" });
      expect(statusShown(s)).toBe(true);
      expect(statusText(s)).toBe("Đường truyền chậm…");
    }
  });

  it("the status pill steps aside while the cloud beside her head says what she is doing", () => {
    const layout = buildLayout();
    const lesson = { connection: "connected", lessonActive: true } as const;
    // no lesson yet, or no connection: the pill is the only place that says so
    expect(statusShown(state({ connection: "connected" }))).toBe(true);
    expect(statusShown(state({ connection: "connecting", lessonActive: true }))).toBe(true);
    expect(statusShown(state({ connection: "disconnected" }))).toBe(true);
    // in a lesson the cloud says it: listening, thinking, speaking, waiting
    for (const phase of ["listening", "thinking", "speaking"] as const) {
      expect(statusShown(state({ ...lesson, phase }))).toBe(false);
    }
    expect(statusShown(state({ ...lesson, holding: true }))).toBe(false);
    expect(statusShown(state({ ...lesson, pending: true }))).toBe(false);
    // a slow line is said nowhere else: the pill comes back for it
    expect(statusShown(state({ ...lesson, phase: "listening", slowLink: true }))).toBe(true);
    expect(statusShown(state({ ...lesson, phase: "speaking", slowLink: true }))).toBe(false);

    renderStatus(layout, state({ ...lesson, phase: "listening" }));
    expect(layout.statusPill.hidden).toBe(true);
    renderStatus(layout, state({ ...lesson, phase: "listening", slowLink: true }));
    expect(layout.statusPill.hidden).toBe(false);
    expect(layout.statusPill.textContent).toContain("Đường truyền chậm…");
    renderStatus(layout, state({ connection: "connected" }));
    expect(layout.statusPill.hidden).toBe(false);
    expect(layout.status.textContent).toBe("Chưa bắt đầu");
  });

  it("status bar enables controls by state", () => {
    const layout = buildLayout();
    renderStatus(layout, state({ connection: "connected", lessonActive: true, pending: true }));
    expect(layout.startButton.getAttribute("aria-label")).toBe("Kết thúc buổi học");
    expect(layout.doneButton.disabled).toBe(false);
    renderStatus(layout, state({ error: { code: "x", message: "lỗi" } }));
    expect(layout.startButton.disabled).toBe(true);
    expect(layout.error.hidden).toBe(false);
    expect(layout.error.textContent).toBe("lỗi");
  });
});
