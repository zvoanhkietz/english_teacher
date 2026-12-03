/**
 * Video-call layout: on the left a call tile with the teacher from the chest up, the learner's
 * self-view and the call controls; on the right the conversation as a chat, plus corrections.
 */
import { AVATARS, BACKGROUNDS } from "../config";
import { el } from "./dom";
import type { HeadCueElements } from "./head-cue";
import { lineIcon } from "./icons";
import { buildProgress, type ProgressElements } from "./lesson-progress";
import { buildMissionCard, type MissionCardElements } from "./mission-card";
import type { StatusElements } from "./status-bar";
import type { TurnBarElements } from "./turn-bar";

export interface Layout
  extends StatusElements,
    TurnBarElements,
    HeadCueElements,
    MissionCardElements,
    ProgressElements {
  /** Asks Emma for a hint; always on the call screen (the chat may be hidden). */
  readonly hintFab: HTMLButtonElement;
  /** "Đợi đã": Emma waits while the learner thinks (see ui/hold.ts). */
  readonly holdButton: HTMLButtonElement;
  /** Back to the home screen, shown while no lesson is running. */
  readonly exitButton: HTMLButtonElement;
  /** "Bài kiểm tra": shown during an exam (chat closed, no hints). */
  readonly examBadge: HTMLElement;
  readonly chatToggle: HTMLButtonElement;
  readonly root: HTMLElement;
  readonly backdrop: HTMLElement;
  readonly avatar: HTMLElement;
  readonly cameraVideo: HTMLVideoElement;
  readonly cameraToggle: HTMLInputElement;
  readonly denoiseToggle: HTMLInputElement;
  readonly avatarSelect: HTMLSelectElement;
  readonly backgroundSelect: HTMLSelectElement;
  readonly captions: HTMLElement;
  readonly corrections: HTMLElement;
  readonly correctionsTab: HTMLButtonElement;
  readonly transcriptTab: HTMLButtonElement;
  readonly level: HTMLElement;
  readonly metrics: HTMLElement;
}

const SVG_NS = "http://www.w3.org/2000/svg";
const ICONS = {
  mic: "M12 15a3 3 0 0 0 3-3V6a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3Zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-2.1A7 7 0 0 0 19 12h-2Z",
  stop: "M7 7h10v10H7z",
  camera: "M4 7h3l2-2h6l2 2h3v12H4V7Zm8 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z",
  wave: "M3 12h2v-2h2v4h2V7h2v10h2V5h2v14h2V9h2v6h2v-2h2v-2h-2V9h-2V7h-2V5h-2v2H9v4H7V8H5v2H3v2Z",
  chat: "M4 4h16v12H7l-3 3V4Zm4 5h8v2H8V9Zm0-3h8v2H8V6Zm0 6h5v2H8v-2Z",
  headphones:
    "M12 4a8 8 0 0 0-8 8v6a2 2 0 0 0 2 2h2v-7H6v-1a6 6 0 1 1 12 0v1h-2v7h2a2 2 0 0 0 2-2v-6a8 8 0 0 0-8-8Z",
} as const;
export type IconName = keyof typeof ICONS;

export function icon(name: IconName): SVGSVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.classList.add("icon");
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

function select(
  id: string,
  options: Readonly<Record<string, { readonly label: string }>>,
  title: string,
): HTMLSelectElement {
  const s = el("select", { id, title, "aria-label": title });
  for (const [value, o] of Object.entries(options)) {
    s.append(el("option", { value, text: o.label }));
  }
  return s;
}

function toggle(id: string, iconName: IconName, label: string, checked: boolean) {
  const input = el("input", { type: "checkbox", id });
  input.checked = checked;
  const wrap = el("label", { class: "chip toggle", for: id, title: label }, [
    input,
    icon(iconName),
    el("span", { text: label }),
  ]);
  return { input, wrap };
}

export function buildLayout(): Layout {
  // --- call tile (left) ---
  const backdrop = el("div", { class: "backdrop", "aria-hidden": "true" });
  const avatar = el("div", { class: "avatar", "data-testid": "avatar" });
  const orb = el("div", { class: "orb", "data-testid": "orb" }, [el("div", { class: "core" })]);
  const status = el("span", { class: "status", "data-testid": "status" });
  const level = el("span", { class: "level", "data-testid": "level" });
  const error = el("div", { class: "toast", role: "alert", "data-testid": "error" });
  const cameraVideo = el("video", {
    class: "camera",
    "data-testid": "camera",
    playsinline: "",
    muted: "",
  });
  cameraVideo.hidden = true;

  // off until the learner turns it on, or a lesson needs it: the camera and the face tracker
  // drain a phone's battery, and most lessons are only talk
  const camera = toggle("camera-toggle", "camera", "Camera", false);
  const denoiseChip = toggle("denoise-toggle", "wave", "Lọc ồn", true);
  const headphones = toggle("headphones", "headphones", "Tai nghe", false);
  const avatarSelect = select("avatar-select", AVATARS, "Chọn nhân vật");
  const backgroundSelect = select("bg-select", BACKGROUNDS, "Chọn phòng");

  const startButton = el("button", { class: "mic", "data-testid": "start", type: "button" });
  const chatToggle = el("button", {
    class: "chip chat-toggle",
    type: "button",
    "data-testid": "chat-toggle",
    title: "Hiện/ẩn khung hội thoại (phím C)",
    "aria-pressed": "false",
  });
  chatToggle.append(icon("chat"), el("span", { text: "Chat" }));
  // the cloud beside her head: what she is doing and what the learner can do (ui/head-cue.ts)
  const cueIcon = el("span", { class: "cue-icon", "aria-hidden": "true" });
  const cueText = el("span", { class: "cue-text", "data-testid": "cue-text" });
  const cueHint = el("span", { class: "cue-hint", "data-testid": "cue-hint" });
  const headCue = el("div", { class: "head-cue", "data-testid": "head-cue", role: "status" }, [
    cueIcon,
    el("span", { class: "cue-words" }, [cueText, cueHint]),
    // the little bubbles that lead from the cloud to her head
    el("span", { class: "cue-tail", "aria-hidden": "true" }, [el("i"), el("i")]),
  ]);
  headCue.hidden = true;
  const doneButton = el("button", {
    class: "done",
    "data-testid": "done",
    type: "button",
    title: "Phím cách",
    text: "Tôi nói xong ␣",
  });

  const statusPill = el("div", { class: "pill status-pill", "data-testid": "status-pill" }, [
    el("span", { class: "dot" }),
    el("span", { class: "name", text: "Emma" }),
    status,
    level,
  ]);
  const mission = buildMissionCard();
  const progress = buildProgress();
  const hintFab = el("button", {
    class: "hint-fab",
    type: "button",
    "data-testid": "hint-call",
    title: "Gợi ý: Emma gợi ý câu bạn có thể nói",
    "aria-label": "Gợi ý",
  });
  hintFab.append(lineIcon("lightbulb", 22), el("span", { text: "Gợi ý" }));
  hintFab.hidden = true;
  const holdButton = el("button", {
    class: "hold",
    type: "button",
    "data-testid": "hold",
    title: "Emma chờ bạn suy nghĩ, không chen vào (bấm lại hoặc nói tiếp để tiếp tục)",
    "aria-pressed": "false",
  });
  holdButton.append(lineIcon("clock", 18), el("span", { text: "Đợi đã" }));
  holdButton.hidden = true;
  const exitButton = el("button", {
    class: "pill call-exit",
    type: "button",
    "data-testid": "call-exit",
  });
  exitButton.append(lineIcon("arrowLeft", 18), el("span", { text: "Trang chủ" }));
  const examBadge = el(
    "div",
    {
      class: "pill exam-badge",
      role: "status",
      "data-testid": "exam-badge",
      title: "Bài kiểm tra: khung chat đóng, không có gợi ý",
    },
    [lineIcon("flag", 16), el("span", { text: "Bài kiểm tra" })],
  );
  examBadge.hidden = true;
  const call = el("section", { class: "call", "aria-label": "Cuộc gọi với giáo viên" }, [
    backdrop,
    el("div", { class: "light", "aria-hidden": "true" }),
    avatar,
    el("div", { class: "orb-wrap" }, [orb]),
    headCue,
    mission.missionCard,
    el("header", { class: "call-top" }, [
      exitButton,
      statusPill,
      examBadge,
      progress.progress,
      el("div", { class: "pill tools" }, [avatarSelect, backgroundSelect]),
    ]),
    error,
    cameraVideo,
    el("footer", { class: "controls" }, [
      el("div", { class: "pill toggles" }, [
        camera.wrap,
        denoiseChip.wrap,
        headphones.wrap,
        chatToggle,
      ]),
      startButton,
      el("div", { class: "turn-actions" }, [hintFab, holdButton, doneButton]),
    ]),
  ]);

  // --- conversation (right) ---
  const transcriptTab = el("button", { class: "tab active", type: "button", text: "Hội thoại" });
  const correctionsTab = el("button", { class: "tab", type: "button", text: "Sửa lỗi" });
  const captions = el("section", {
    class: "captions",
    "data-testid": "captions",
    "aria-live": "polite",
  });
  const corrections = el("section", { class: "corrections", "data-testid": "corrections" });
  corrections.hidden = true;
  const turnText = el("span", { class: "turn-text", "data-testid": "turn-text" });
  const hintButton = el("button", {
    class: "hint",
    type: "button",
    "data-testid": "hint",
    title: "Emma gợi ý vài câu bạn có thể nói",
    text: "Gợi ý",
  });
  hintButton.prepend(lineIcon("lightbulb", 16));
  const turnBar = el("div", { class: "turn", "data-testid": "turn", "aria-live": "polite" }, [
    el("span", { class: "turn-dot", "aria-hidden": "true" }),
    turnText,
    hintButton,
  ]);
  const chat = el("aside", { class: "chat", "aria-label": "Cuộc hội thoại" }, [
    el("nav", { class: "tabs" }, [transcriptTab, correctionsTab]),
    captions,
    corrections,
    turnBar,
  ]);

  const metrics = el("div", { class: "metrics", "data-testid": "metrics" });
  const root = el("main", { class: "app" }, [call, chat, metrics]);
  return {
    root,
    backdrop,
    avatar,
    statusPill,
    status,
    orb,
    startButton,
    doneButton,
    headphones: headphones.input,
    error,
    cameraVideo,
    cameraToggle: camera.input,
    denoiseToggle: denoiseChip.input,
    avatarSelect,
    backgroundSelect,
    captions,
    corrections,
    correctionsTab,
    transcriptTab,
    level,
    metrics,
    turnBar,
    turnText,
    hintButton,
    chatToggle,
    headCue,
    cueIcon,
    cueText,
    cueHint,
    ...mission,
    ...progress,
    hintFab,
    holdButton,
    exitButton,
    examBadge,
  };
}
