import { ApiClient } from "./api/client";
import { MicVad } from "./audio/mic-vad";
import { PcmPlayer } from "./audio/pcm-player";
import { startCamera } from "./camera/camera";
import { Coach } from "./coach";
import { loadPreferences, savePreferences } from "./state/preferences";
import { loadProfileId, saveProfileId } from "./state/session";
import { App } from "./ui/app";
import { buildLayout } from "./ui/layout";
import { buildShell, renderConnection } from "./ui/shell";
import "./ui/styles/tokens.css";
import "./ui/styles/call.css";
import "./ui/styles/chat.css";
import "./ui/styles/shell.css";
import "./ui/styles/pages.css";
import "./ui/styles/report.css";

const layout = buildLayout();
const shell = buildShell(layout.root);
document.getElementById("app")?.replaceChildren(shell.root);

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

async function fetchToken(): Promise<string> {
  const res = await fetch("/token");
  if (!res.ok) throw new Error(`token: ${res.status}`);
  const body: unknown = await res.json();
  if (typeof body !== "object" || body === null || !("token" in body)) {
    throw new Error("token: bad response");
  }
  return String(body.token);
}

const wsUrl = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

const app = new App({
  layout,
  wsUrl,
  fetchToken,
  createSocket: (url) => new WebSocket(url),
  createAudio: async () => {
    const ctx = new AudioContext();
    await ctx.resume();
    return new PcmPlayer(ctx);
  },
  createMic: (callbacks, options) => MicVad.create(callbacks, options),
  newId: () => crypto.randomUUID(),
  nowMs: () => performance.now(),
  createAvatar: async (node, preset) =>
    (await import("./avatar/live2d-avatar")).createLive2DAvatar(node, preset),
  preferences: loadPreferences(storage(), location.search),
  savePreferences: (p) => savePreferences(storage(), p),
  reload: () => location.reload(),
  startCamera: (video) => startCamera(video),
  onLessonSaved: (lessonId) => coach.lessonSaved(lessonId),
  onReportReady: (lessonId) => coach.reportReady(lessonId),
  onExit: () => coach.goHome(),
});

const coach = new Coach({
  shell,
  api: new ApiClient({ fetch: (url, init) => fetch(url, init), fetchToken }),
  lesson: {
    setProfile: (id) => app.setProfile(id),
    start: (mission) => void app.startLesson(mission ?? null),
    setVisible: (visible) => app.setVisible(visible),
    isActive: () => app.store.current.lessonActive,
  },
  nav: {
    get: () => location.hash,
    set: (hash) => {
      location.hash = hash;
    },
  },
  session: {
    load: () => loadProfileId(storage()),
    save: (id) => saveProfileId(storage(), id),
  },
  now: () => new Date(),
  wide: () => window.matchMedia("(min-width: 900px)").matches,
  looks: { get: () => app.looks(), set: (kind, id) => app.setLook(kind, id) },
});

let lessonActive = false;
let everConnected = false;
app.store.subscribe((state) => {
  everConnected ||= state.connection === "connected";
  renderConnection(shell, state.connection === "connected", everConnected);
  if (state.lessonActive === lessonActive) return;
  lessonActive = state.lessonActive;
  coach.lessonActiveChanged();
});
window.addEventListener("hashchange", () => coach.onHashChange());

coach.start();
void app.connect();

// installable app (PWA): only for the built app, never during development
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {
    // no offline cache; the app works the same
  });
}
