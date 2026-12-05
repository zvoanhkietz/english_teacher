/** Wires store, socket, microphone, camera, avatar and speech playback to the layout. */

import { BargeInController } from "../audio/barge-in";
import type { SpeechEndInfo } from "../audio/early-preview";
import { headsetInUse } from "../audio/headset";
import { type MicReport, MicWatch } from "../audio/mic-health";
import type { MicVad } from "../audio/mic-vad";
import { type AudioOut, SpeechQueue } from "../audio/speech-queue";
import { type Encode, UtteranceUpload } from "../audio/utterance-upload";
import { type Acting, moodNow, segmentActing } from "../avatar/speech-cues";
import type { AvatarHandle } from "../avatar/types";
import type { CameraHandle } from "../camera/camera";
import { VisionLink } from "../camera/vision-link";
import { AVATARS, type AvatarPreset, BACKGROUNDS } from "../config";
import { LoopMeter } from "../perf/load-meter";
import type { ServerJson, ServerOf, SpeechAudio } from "../protocol";
import { defaultPreferences, type Preferences } from "../state/preferences";
import { Store, type UiState } from "../state/store";
import { TutorSocket } from "../ws/client";
import { DirectLink, type Relay, SOCKET_ROAD } from "../ws/direct-link";
import { renderCaptions, renderCorrections, renderLevel, renderMetrics } from "./captions";
import { type BusyCode, busyText, isBusy } from "./connection";
import { renderHeadCue } from "./head-cue";
import { HoldControl, holdView, renderHold } from "./hold";
import type { Layout } from "./layout";
import {
  confirmEarlyEnd,
  DEFAULT_GOAL,
  goalFor,
  type LessonCounts,
  type LessonGoal,
  type MissionAsk,
  missingText,
  progressView,
  qualified,
  renderProgress,
  type TalkNow,
} from "./lesson-progress";
import {
  type LessonMission,
  missionCardView,
  needsCamera,
  renderMissionCard,
} from "./mission-card";
import { showPronCard } from "./pron-card";
import { roundCardView } from "./round-card";
import { renderStatus } from "./status-bar";
import { renderTurn, turnInfo } from "./turn-bar";

export interface AppDeps {
  readonly layout: Layout;
  readonly wsUrl: string;
  readonly fetchToken: () => Promise<string>;
  readonly createSocket: (url: string) => WebSocket;
  /** Created inside the Start click so the browser allows audio playback. */
  readonly createAudio: () => Promise<AudioOut>;
  readonly createMic: (
    cb: Parameters<typeof MicVad.create>[0],
    options: Parameters<typeof MicVad.create>[1],
  ) => Promise<MicVad>;
  readonly newId: () => string;
  readonly nowMs: () => number;
  /** 3D teacher; when missing or failing to load, the animated orb and plain audio are used. */
  readonly createAvatar?: (node: HTMLElement, preset: AvatarPreset) => Promise<AvatarHandle>;
  readonly preferences?: Preferences;
  readonly savePreferences?: (p: Preferences) => void;
  /** Changing the avatar needs a fresh 3D scene. */
  readonly reload?: () => void;
  readonly startCamera?: (video: HTMLVideoElement) => Promise<CameraHandle>;
  /** The lesson that just ended was stored under this id (only for lessons with a profile). */
  readonly onLessonSaved?: (lessonId: string) => void;
  /** Grading of that lesson finished (or failed): its report can be reloaded. */
  readonly onReportReady?: (lessonId: string) => void;
  /** A lesson could not start because Emma is busy (`text` says why). */
  readonly onBusy?: (code: BusyCode, text: string) => void;
  /** "Trang chủ" on the call screen while no lesson is running. */
  readonly onExit?: () => void;
  /** Runs `tick` every second during a lesson; returns how to stop it. */
  readonly everySecond?: (tick: () => void) => () => void;
  /** Compresses a recording before it is sent; without it recordings go as raw samples. */
  readonly encodeUtterance?: Encode;
  /** Makes a peer connection for the direct path to the teacher's computer; without it
   *  everything goes through the socket (see ws/direct-link.ts). */
  readonly createPeer?: (stun: readonly string[], relays?: readonly Relay[]) => RTCPeerConnection;
}

const RELEASE_AFTER_MS = 30_000; // leaving the call screen briefly keeps the connection
const REPORT_WAIT_MS = 180_000; // a lesson's grade usually comes well within this
const CONNECT_FOR_LESSON_MS = 15_000;

/** The error shown while the phone keeps the microphone's audio stopped. */
const MIC_ASLEEP = "mic_asleep";
/** The error shown while the microphone cannot be had back (another tab or app may hold it). */
export const MIC_STUCK = "mic_stuck";
/** Looks without a working microphone before the learner is told what to do (about 20 s). */
export const MIC_STUCK_LOOKS = 3;
const MIC_STUCK_VI =
  "Emma chưa nghe được micro. Micro có thể đang bị một tab hoặc ứng dụng khác giữ: hãy đóng các " +
  "tab Emma khác, hoặc tắt hẳn trình duyệt rồi mở lại. Mình vẫn đang thử mở lại micro; chạm vào " +
  "màn hình một lần cũng giúp bật lại loa và micro.";
/** "End" asked of the server: with no answer this long, the lesson ends here (2026-12-05: a
 * learner whose page lost its microphone could not leave the lesson and closed the browser). */
export const END_WAIT_MS = 5000;
/** The chat panel has its final size this long after it was opened. */
const CHAT_SETTLE_MS = 300;
/** How long the mission card stays up at the start of a lesson. */
export const MISSION_CARD_S = 8;
/** Dead looks in a row before the learner is asked to tap (the first is often a slow start). */
const DEAD_LOOKS_TO_TELL = 2;
/** The server keeps this much of a journal line (ClientDiag.detail). */
const DIAG_DETAIL_MAX = 400;
/** Looks at a microphone that delivers pure silence before it is opened again, unfiltered. */
const SILENT_LOOKS_TO_REOPEN = 3;
/**
 * A lesson cut by a drop waits this long here for the connection to come back: a little longer
 * than the server keeps it (server config reconnect_grace_s, 90 s), so the server decides.
 */
export const RESUME_GIVE_UP_MS = 100_000;
/** The error shown when a lesson cut by a drop could not be picked up again. */
export const LESSON_DROPPED = "lesson_dropped";
const LESSON_DROPPED_VI =
  "Mất kết nối quá lâu nên buổi học đã dừng. Phần đã học vẫn được lưu, nhiệm vụ còn dở " +
  "không bị tính là bỏ dở. Bạn bắt đầu buổi mới nhé.";

export class App {
  readonly store = new Store();
  private readonly socket: TutorSocket;
  private queue: SpeechQueue | null = null;
  private bargeIn: BargeInController | null = null;
  private learnerTalking = false;
  /** The sound being recorded began before the lesson did. */
  private spokenBeforeLesson = false;
  /** The preview sent ahead while the learner paused (audio/early-preview.ts). */
  private aheadId: string | null = null;
  /** When the learner stopped speaking (ms, nowMs clock): the wait until Emma's voice. */
  private waitFrom: number | null = null;
  private waitAhead = false;
  /** When the learner's last recording was sent, and her turn then: her reply's arrival. */
  private sentAt: number | null = null;
  private sentInTurn = 0;
  /** This connection asked the server for the TURN relay already. */
  private relayAsked = false;
  /** A lesson ended and closed the microphone: the next one makes her audio anew. */
  private audioStale = false;
  /** This lesson's microphone was opened again because it heard nothing (done once a lesson). */
  private reopenedSilentMic = false;
  /** Whether the devices' names showed a headset at the last look (null: not looked yet). */
  private headsetFound: boolean | null = null;
  /** The noise filter is left out until the app is opened again: with it the mic was silent. */
  private withoutFilter = false;
  /** Gestures waiting for their words to play, by "turn:segment". */
  /** What she does as each spoken segment starts to be heard, by "turn:segment". */
  private readonly cues = new Map<string, Acting>();
  /** The feeling the teacher wrote for the turn being heard (plain sentences return to it). */
  private turnMood: { readonly turnId: number; readonly mood: string | null } = {
    turnId: -1,
    mood: null,
  };
  private mic: MicVad | null = null;
  private readonly micWatch = new MicWatch({
    health: () => this.mic?.health() ?? null,
    expected: () => !document.hidden && this.socket.isOpen,
    report: (what, detail) => this.diag(what, what === "mic" ? this.withLoad(detail) : detail),
    revive: (health, looks) => this.reviveMic(health, looks),
    recovered: () => {
      const code = this.store.current.error?.code;
      if (code === MIC_ASLEEP || code === MIC_STUCK) this.store.dispatch({ type: "clearError" });
    },
    silent: (health, looks) => this.onSilentMic(health, looks),
    missing: (looks) => this.onMissingMic(looks),
  });
  private readonly upload: UtteranceUpload;
  /** The direct path for what this device sends (null: this browser cannot, socket only). */
  private readonly direct: DirectLink | null;
  /** How much the page's main thread is held up (written with each microphone report). */
  private readonly loop = new LoopMeter();
  private out: AudioOut | null = null;
  private avatar: AvatarHandle | null = null;
  private readonly avatarReady: Promise<AvatarHandle | null>;
  private readonly vision: VisionLink | null;
  private prefs: Preferences;
  /** Who is learning; lessons without a profile are not saved. */
  private profileId: string | null = null;
  private mission: LessonMission | null = null; // what the current lesson practises
  private nextMission: LessonMission | null = null; // set by startLesson, used once
  private missionDismissed = false;
  /** Seconds the mission card has been up in this lesson (it hides by itself). */
  private missionShownS = 0;
  private goal: LessonGoal = DEFAULT_GOAL; // when a lesson counts (the server says)
  private ask: MissionAsk | null = null; // what this lesson's mission asks (the server says)
  /** A free talk ends by itself after this long (server learner/free_talk.py; 0: no limit). */
  private timeLimitS = 0;
  private talk: TalkNow | null = null; // a conversation mission, as the server counts it
  /** Exam conditions: the chat stays closed and no hint can be asked for. */
  private exam = false;
  private lessonStartMs = 0;
  private learnerTurns = 0;
  private learnerSpoke = false; // since Emma's last turn
  private rounds = 0;
  private roundPoints = 0;
  private stopTicking: (() => void) | null = null;
  /** The call screen is on show (it stays loaded while other pages are open). */
  private visible = true;
  /** A lesson was saved and its grade is still to come (told over the connection). */
  private awaitingReport = false;
  /** Ends a lesson cut by a drop when no connection came back for it in time. */
  private giveUp: ReturnType<typeof setTimeout> | null = null;
  /** "End" was sent; the lesson ends here if the server does not answer in time. */
  private endWait: ReturnType<typeof setTimeout> | null = null;
  /** The microphone is being opened again (one at a time). */
  private reopening = false;
  /** A microphone was opened on this page: only then is one missing worth getting back. */
  private hadMic = false;
  private releaseTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly hold = new HoldControl({
    state: () => this.store.current,
    setHolding: (on) => this.store.dispatch({ type: "hold", on }),
    send: (on) => {
      if (this.store.current.lessonActive) this.socket.sendJson({ type: "turn.hold", on });
    },
    setTimer: (fn, ms) => setTimeout(fn, ms),
    clearTimer: (handle) => clearTimeout(handle as ReturnType<typeof setTimeout>),
  });

  constructor(private readonly deps: AppDeps) {
    this.prefs = deps.preferences ?? defaultPreferences();
    this.store.dispatch({ type: "headphones", value: this.prefs.headphones });
    navigator.mediaDevices?.addEventListener?.("devicechange", () => void this.checkHeadset());
    this.applyBackground();
    this.upload = new UtteranceUpload({
      encode: deps.encodeUtterance,
      send: (frame) => {
        if (this.store.current.lessonActive) this.socket.sendBinary(frame);
      },
      now: deps.nowMs,
      after: (ms, run) => {
        setTimeout(run, ms);
      },
      report: (what, detail) => this.diag(what, detail),
      weak: (weak) => this.onWeakConnection(weak),
    });
    const createPeer = deps.createPeer;
    this.direct = createPeer
      ? new DirectLink({
          createPeer,
          answer: (sdp) => this.socket.sendJson({ type: "rtc.answer", sdp }),
          changed: (road) => this.diag("link", road),
          received: (frame) => this.socket.directFrame(frame),
        })
      : null;
    this.socket = new TutorSocket(
      deps.wsUrl,
      {
        onOpen: () => this.store.dispatch({ type: "connection", value: "connected" }),
        onClose: (code, willRetry) => this.onSocketClosed(code, willRetry),
        onJson: (msg) => this.onServerJson(msg),
        onAudio: (audio, via) => {
          this.noteArrival(audio, via);
          if (audio.header.cue) this.playCue(audio);
          else this.queue?.push(audio);
        },
        onBadMessage: () => undefined,
      },
      {
        createSocket: deps.createSocket,
        fetchToken: deps.fetchToken,
        // wrapped: the browser's setTimeout refuses to be called as another object's method
        schedule: (fn, ms) => {
          setTimeout(fn, ms);
        },
        direct: this.direct ?? undefined,
        resume: () => this.store.current.lessonActive && this.store.current.lessonInterrupted,
      },
    );
    let wasInLesson = false;
    this.store.subscribe((state) => {
      if (state.lessonActive === wasInLesson) return;
      wasInLesson = state.lessonActive;
      this.needConnection(); // a lesson that ended may let the connection go
    });
    this.vision = deps.startCamera
      ? new VisionLink(
          {
            json: (msg) => this.socket.sendJson(msg),
            binary: (frame) => this.socket.sendBinary(frame),
          },
          deps.startCamera,
          deps.layout.cameraVideo,
        )
      : null;
    this.avatarReady = this.loadAvatar();
    this.store.subscribe((s) => {
      this.render(s);
      this.updateListening(); // her pose follows "waiting for you" too
    });
    this.bindControls();
    this.render(this.store.current);
  }

  private async loadAvatar(): Promise<AvatarHandle | null> {
    if (!this.deps.createAvatar) return null;
    try {
      this.avatar = await this.deps.createAvatar(
        this.deps.layout.avatar,
        AVATARS[this.prefs.avatar],
      );
      this.deps.layout.root.classList.add("has-avatar");
      return this.avatar;
    } catch {
      this.store.dispatch({
        type: "localError",
        code: "avatar_failed",
        message: "Không tải được nhân vật 3D; Emma vẫn nói chuyện bình thường.",
      });
      return null;
    }
  }

  private onServerJson(msg: ServerJson): void {
    if (msg.type === "error" && isBusy(msg.code)) {
      // the lesson did not start (another device of this account, or Emma is full): undo the
      // start on this screen and say why; the rest of the app keeps working
      void this.onLessonFinished();
      this.deps.onBusy?.(msg.code, busyText(msg.code, msg.messageVi));
      return;
    }
    if (msg.type === "lesson.resumed") {
      this.onResumed(msg);
      return;
    }
    if (msg.type === "ready" && msg.lessonGoal) this.goal = msg.lessonGoal;
    if (msg.type === "ready") {
      this.upload.serverReadsCompressed(msg.opus, msg.early);
      this.relayAsked = false; // a new connection may ask again
    }
    if (msg.type === "lesson.info") {
      this.ask = { turns: msg.turns, rounds: msg.rounds };
      this.timeLimitS = msg.timeLimitS;
      this.setExam(msg.exam);
      this.render(this.store.current);
      return;
    }
    if (msg.type === "talk.progress") {
      const { share, needShare, reached, missingVi } = msg;
      this.talk = { share, needShare, reached, missing: missingVi };
      this.render(this.store.current);
      return;
    }
    if (msg.type === "stt.result" && msg.text.trim()) this.learnerSpoke = true;
    if (msg.type === "turn.end" && this.learnerSpoke) {
      this.learnerSpoke = false; // Emma answered: that was one learner turn
      this.learnerTurns += 1;
      this.render(this.store.current);
    }
    switch (msg.type) {
      case "avatar.mood":
        this.avatar?.controls.mood(msg.name);
        return;
      case "avatar.gesture":
        this.avatar?.controls.gesture(msg.name);
        return;
      case "speech.segment":
        // her gesture and feeling go with these words: shown when they start to be heard
        this.cues.set(`${msg.turnId}:${msg.segmentId}`, segmentActing(msg, msg.text, msg.lang));
        this.store.dispatch({ type: "server", msg });
        return;
      case "vision.request":
        void this.vision?.sendFrame();
        return;
      case "rtc.offer":
        void this.direct?.accept(msg.sdp, msg.stun, msg.ice);
        return;
      case "utterance.received":
        this.upload.received(msg.utteranceId, msg.ok);
        return;
      case "barge.confirm":
        if (this.queue?.activeTurn === msg.turnId) this.bargeIn?.confirm();
        return;
      case "lesson.saved":
        this.awaitingReport = true; // the report page also polls: this is only a shortcut
        setTimeout(() => {
          this.awaitingReport = false;
          this.needConnection();
        }, REPORT_WAIT_MS);
        this.deps.onLessonSaved?.(msg.lessonId);
        return;
      case "lesson.report_ready":
        this.awaitingReport = false;
        this.needConnection();
        this.deps.onReportReady?.(msg.lessonId);
        return;
      case "pron.result":
        showPronCard(this.deps.layout.root, msg);
        return;
      case "round.result":
        this.rounds += 1;
        this.roundPoints += msg.points;
        // a repeat that was just shown word by word needs no second line with the same number
        if (!(msg.kind === "shadow" && this.deps.layout.root.querySelector(".pron-card"))) {
          const shown = roundCardView(msg);
          this.store.dispatch({
            type: "roundScore",
            id: `r-${this.rounds}`,
            title: shown.title,
            score: { tone: shown.tone, points: shown.score, detail: shown.detail },
          });
        }
        this.render(this.store.current);
        return;
      default:
        this.store.dispatch({ type: "server", msg });
        if (msg.type === "state") this.updateListening();
        if (msg.type === "state" && msg.state === "idle") void this.onLessonFinished();
    }
  }

  /** Open the live connection now (it keeps retrying on its own). */
  async connect(): Promise<void> {
    this.cancelRelease();
    if (this.socket.isOpen || this.socket.isConnecting) return;
    this.store.dispatch({ type: "connection", value: "connecting" });
    await this.socket.start(this.store.current.headphones);
  }

  /** The live connection is only for lessons: keep it while the call screen is open, a lesson
   * runs or its grade is awaited; otherwise close it after a short grace. */
  needConnection(): void {
    const wanted = this.visible || this.store.current.lessonActive || this.awaitingReport;
    if (wanted) {
      void this.connect();
      return;
    }
    if (this.releaseTimer !== null || !(this.socket.isOpen || this.socket.isConnecting)) return;
    this.releaseTimer = setTimeout(() => {
      this.releaseTimer = null;
      if (this.visible || this.store.current.lessonActive || this.awaitingReport) return;
      this.socket.close();
      this.store.dispatch({ type: "connection", value: "idle" });
    }, RELEASE_AFTER_MS);
  }

  /** The page came back (screen unlocked, network up): reconnect at once if it is needed. */
  wake(): void {
    if (this.visible || this.store.current.lessonActive || this.awaitingReport) this.socket.wake();
  }

  private cancelRelease(): void {
    if (this.releaseTimer !== null) clearTimeout(this.releaseTimer);
    this.releaseTimer = null;
  }

  /** Resolves once connected; rejects after `ms`. */
  private whenConnected(ms: number): Promise<void> {
    if (this.socket.isOpen) return Promise.resolve();
    void this.connect();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        stop();
        reject(new Error("not connected"));
      }, ms);
      const stop = this.store.subscribe((s) => {
        if (s.connection !== "connected") return;
        clearTimeout(timer);
        stop();
        resolve();
      });
    });
  }

  setProfile(profileId: string | null): void {
    this.profileId = profileId;
  }

  /** Start a lesson unless one is running (the home screen's buttons), maybe with a mission. */
  async startLesson(mission: LessonMission | null = null): Promise<void> {
    if (this.store.current.lessonActive) return;
    this.nextMission = mission;
    this.missionDismissed = false;
    await this.toggleLesson();
  }

  /** Other pages are open: no rendering, and the call's keyboard shortcuts are off. */
  setVisible(visible: boolean): void {
    this.visible = visible;
    this.needConnection();
    if (visible && !document.hidden) this.avatar?.controls.resume();
    else this.avatar?.controls.pause();
  }

  /** Time, turns and challenge rounds of the running lesson. */
  counts(): LessonCounts {
    const elapsedS = this.lessonStartMs ? (this.deps.nowMs() - this.lessonStartMs) / 1000 : 0;
    return {
      elapsedS,
      turns: this.learnerTurns,
      rounds: this.rounds,
      points: this.roundPoints,
      talk: this.talk,
    };
  }

  async toggleLesson(): Promise<void> {
    if (this.store.current.lessonActive) {
      const counts = this.counts();
      const goal = this.lessonGoal();
      const end = () => {
        // cut off: the server cannot hear "end"; it closes the waiting lesson by itself
        if (this.store.current.lessonInterrupted) {
          void this.onLessonFinished();
          return;
        }
        this.socket.sendJson({ type: "lesson.end" });
        this.waitForEnd();
      };
      // only lessons of a profile earn or lose XP
      if (this.profileId && !qualified(counts, goal)) {
        const what = this.exam ? "exam" : this.mission ? "mission" : "free";
        confirmEarlyEnd(this.deps.layout.root, missingText(counts, goal), end, what);
      } else {
        end();
      }
      return;
    }
    try {
      await this.whenConnected(CONNECT_FOR_LESSON_MS);
    } catch {
      this.store.dispatch({
        type: "localError",
        code: "not_connected",
        message: "Chưa kết nối được với Emma. Kiểm tra mạng rồi bấm bắt đầu lại.",
      });
      return;
    }
    // a mission belongs to the one start it was chosen for (the call's own button starts plain)
    this.mission = this.nextMission;
    this.nextMission = null;
    this.ask = null;
    this.timeLimitS = 0;
    this.setExam(this.mission?.exam ?? false); // locked before the first word, not after
    try {
      await this.ensureAudio();
      await this.mic?.start();
    } catch {
      this.store.dispatch({
        type: "localError",
        code: "mic_denied",
        message:
          "Không mở được micro. Cho phép Chrome dùng micro (biểu tượng ổ khoá trên thanh địa chỉ, " +
          "và System Settings › Privacy & Security › Microphone), rồi tải lại trang.",
      });
      return;
    }
    const cameraOk = await this.startCameraIfWanted();
    this.queue?.startLesson();
    this.socket.resetAudio(); // her turns are numbered from 1 again
    this.lessonStartMs = this.deps.nowMs();
    this.learnerTurns = 0;
    this.learnerSpoke = false;
    this.rounds = 0;
    this.roundPoints = 0;
    this.talk = null;
    this.stopTicking?.();
    const every =
      this.deps.everySecond ??
      ((tick: () => void) => {
        const id = window.setInterval(tick, 1000);
        return () => window.clearInterval(id);
      });
    this.micWatch.reset();
    this.reopenedSilentMic = false;
    this.upload.reset();
    this.loop.restart();
    this.missionShownS = 0;
    this.stopTicking = every(() => {
      this.loop.tick(this.deps.nowMs());
      this.missionShownS += 1;
      // read once, it has done its job: left up, it stayed over her for the whole lesson
      if (this.missionShownS >= MISSION_CARD_S) this.missionDismissed = true;
      this.micWatch.tick();
      this.mic?.everySecond(); // the noise filter rests while the room is quiet
      this.render(this.store.current);
    });
    this.store.dispatch({ type: "lesson", active: true }); // also clears old errors
    if (!cameraOk) {
      this.store.dispatch({
        type: "localError",
        code: "camera_denied",
        message:
          "Không mở được camera; Emma vẫn dạy bình thường nhưng không nhìn thấy bạn. " +
          "Cho phép Chrome dùng camera rồi bật lại ô Camera.",
      });
    }
    if (this.mic && !this.mic.echoCancellation() && !this.store.current.headphones) {
      this.store.dispatch({
        type: "localError",
        code: "no_aec",
        message: "Trình duyệt không bật được khử tiếng vọng. Bạn nên đeo tai nghe.",
      });
    }
    // the teacher should know how she looks (a witch hat on Mao, a school blazer on Haru...)
    const who = this.profileId ? { profileId: this.profileId } : {};
    const task = this.mission && this.profileId ? { missionId: this.mission.id } : {};
    this.socket.sendJson({ type: "lesson.start", avatar: this.prefs.avatar, ...who, ...task });
    this.socket.sendJson({ type: "ui.chat", open: this.chatOpen() });
  }

  /** The goal of the running lesson: what its mission asks, else the general one. */
  private lessonGoal(): LessonGoal {
    return goalFor(this.goal, this.ask);
  }

  /** The chat as it is on screen: the learner's choice, except in an exam (always closed). */
  private chatOpen(): boolean {
    return this.prefs.chat && !this.exam;
  }

  /**
   * Exam conditions on or off. The lock is real: the panel is closed, its toggle and the hint
   * buttons do nothing, and the server is told the chat is closed (an exam read from the
   * transcript does not count). The learner's own chat setting comes back afterwards.
   */
  private setExam(on: boolean): void {
    const changed = this.exam !== on;
    this.exam = on;
    const { layout } = this.deps;
    layout.root.dataset.exam = String(on);
    layout.examBadge.hidden = !on;
    layout.chatToggle.disabled = on;
    this.applyChat();
    if (changed) this.tellChat();
  }

  /** Listening only counts in full when the transcript is not on screen: say which it is. */
  private tellChat(): void {
    if (this.store.current.lessonActive) {
      this.socket.sendJson({ type: "ui.chat", open: this.chatOpen() });
    }
  }

  /** Starts the camera (if the toggle is on) and sends a first view for the greeting. */
  private async startCameraIfWanted(): Promise<boolean> {
    const toggle = this.deps.layout.cameraToggle;
    // a lesson played through the camera turns it on by itself; otherwise it is the learner's
    if (this.vision && needsCamera(this.mission) && !toggle.checked) toggle.checked = true;
    if (!this.vision || !toggle.checked) return true;
    const ok = await this.vision.enable();
    if (ok) await this.vision.sendFrame();
    return ok;
  }

  /**
   * "Go on.": a short cue while the learner thinks. It is not one of her turns, so it skips the
   * speech queue (no caption, no barge-in, nothing reported back).
   */
  private playCue(audio: SpeechAudio): void {
    if (!this.store.current.lessonActive || this.queue?.playing) return;
    this.out?.enqueue(audio, () => undefined);
  }

  forceEnd(): void {
    if (this.store.current.lessonActive) this.socket.sendJson({ type: "turn.force_end" });
  }

  /**
   * The microphone opens first, then her audio is made: on Android audio made before the
   * microphone switches the phone to call mode stalls (Emma silent, the voice detector late).
   */
  private async ensureAudio(): Promise<void> {
    await this.ensureMic();
    await this.mic?.start();
    void this.checkHeadset(); // names are known once the microphone is allowed
    if (this.audioStale) await this.renewAudio();
    if (!this.out) {
      const avatar = await this.avatarReady;
      if (avatar) await avatar.start(); // inside the click: audio may start
      const out = avatar ? avatar.out : await this.deps.createAudio();
      const queue = new SpeechQueue(
        out,
        (msg) => this.socket.sendJson(msg),
        (playing) => {
          this.bargeIn?.onPlayingChange(playing);
          if (playing) this.heardEmma();
          else this.noteDry(out);
        },
        (turnId, segmentId) => this.segmentStarted(turnId, segmentId),
      );
      this.out = out;
      this.queue = queue;
      this.bargeIn = new BargeInController({
        isPlaying: () => queue.playing,
        bargeIn: () => queue.bargeIn(),
        setGain: (g) => out.setGain(g),
        setVad: (t) => this.mic?.setThresholds(t),
        send: (msg) => this.socket.sendJson(msg),
        now: this.deps.nowMs,
        headphones: () => this.store.current.headphones,
      });
    }
  }

  /** Her voice ran dry mid-sentence (a late piece): how often, for the lesson journal. */
  private noteDry(out: AudioOut): void {
    const dry = out.takeDry?.();
    if (dry && dry.count > 0) this.diag("dry", `n=${dry.count} ms=${dry.ms}`);
  }

  private async ensureMic(): Promise<void> {
    if (!this.mic) {
      this.mic = await this.deps.createMic(
        {
          onSpeechStart: () => {
            this.spokenBeforeLesson = !this.store.current.lessonActive;
            this.diag("vad.start", `playing=${this.queue?.playing ?? false}`);
            this.bargeIn?.onSpeechStart();
            // hold still and listen, unless she is talking (that sound may be her own echo)
            if (!this.queue?.playing) this.setLearnerTalking(true);
          },
          onSpeechRealStart: () => {
            this.diag("vad.real", `playing=${this.queue?.playing ?? false}`);
            // a sound from before the lesson is dropped (see onUtterance): not announced either
            if (!this.spokenBeforeLesson) this.bargeIn?.onSpeechRealStart();
          },
          onMisfire: () => {
            this.diag("vad.misfire");
            this.bargeIn?.onMisfire();
            this.setLearnerTalking(false);
          },
          onSpeechEnd: (audio, info) => this.onUtterance(audio, info),
          onPreview: (audio) => this.onPreview(audio),
          onTrackEnded: () => this.onMicLost(),
        },
        { denoise: this.prefs.denoise && !this.withoutFilter },
      );
      this.hadMic = true;
    }
  }

  /**
   * Her body goes with her words: as a segment starts to be heard she shows the feeling and makes
   * the gesture written for it (her own tags, or what the words themselves call for).
   */
  private segmentStarted(turnId: number, segmentId: number): void {
    const cue = this.cues.get(`${turnId}:${segmentId}`);
    if (cue) {
      const feeling = moodNow(cue, this.turnMood.turnId === turnId ? this.turnMood.mood : null);
      this.turnMood = { turnId, mood: feeling.turnMood };
      this.avatar?.controls.mood(feeling.show);
      if (cue.gesture) this.avatar?.controls.gesture(cue.gesture, cue.hold);
    }
    for (const k of this.cues.keys()) {
      const [t, sId] = k.split(":").map(Number);
      if ((t ?? 0) < turnId || (t === turnId && (sId ?? 0) <= segmentId)) this.cues.delete(k);
    }
  }

  /** Hidden by default: on a call you listen; open it when you need to read. */
  private toggleChat(): void {
    if (this.exam) return; // closed for the whole exam
    this.updatePrefs({ ...this.prefs, chat: !this.prefs.chat });
    this.applyChat();
    this.tellChat();
    if (this.chatOpen()) this.showLastMessage();
  }

  /** The chat was just opened: show where the conversation is now, not where it was left. */
  private showLastMessage(): void {
    const { captions } = this.deps.layout;
    const toEnd = () => {
      captions.scrollTop = captions.scrollHeight;
    };
    toEnd();
    // and again once the panel has settled: measured as it opens, the end was a few pixels
    // short (the bar under the messages takes its place a moment later)
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(toEnd);
    setTimeout(toEnd, CHAT_SETTLE_MS);
  }

  private applyChat(): void {
    const { layout } = this.deps;
    const open = this.chatOpen();
    layout.root.dataset.chat = open ? "open" : "closed";
    layout.chatToggle.setAttribute("aria-pressed", String(open));
    renderHeadCue(layout, this.store.current);
  }

  private askHint(): void {
    if (this.exam) return; // no help in an exam
    if (this.store.current.lessonActive) this.socket.sendJson({ type: "hint.request" });
  }

  private setLearnerTalking(on: boolean): void {
    this.learnerTalking = on;
    this.store.dispatch({ type: "learnerSpeaking", value: on });
    this.updateListening();
  }

  /**
   * While the learner talks she holds still, leans in and nods; while she works out her answer
   * her eyes look away. She moves freely again when she starts to speak.
   */
  private updateListening(): void {
    // she also keeps listening (leaning in, nodding) while she waits for them to go on
    const { pending, holding } = this.store.current;
    this.avatar?.controls.listen(this.learnerTalking || pending || holding);
    this.avatar?.controls.think(this.store.current.phase === "thinking");
  }

  /** The microphone report, with how well this device is keeping up (see load-meter.ts). */
  private withLoad(detail: string): string {
    const face = this.vision?.cost();
    // also the road this device's messages take: "direct host/v4" (home network) ... "socket"
    const road = (this.direct?.road ?? SOCKET_ROAD).replace(" ", ":");
    // why the direct path did not open (which kinds of address each side had): Task 5
    const failed = this.direct?.failure;
    const lens = this.vision?.lens(); // what the camera's zoom offered, and what was set
    const drawn = this.avatar?.controls.stats?.(); // how hard the GPU works (admin note #44)
    const seen = `${face ? ` face=${face}` : ""}${lens ? ` cam=${lens}` : ""}${drawn ? ` ${drawn}` : ""}`;
    return `${detail} ${this.loop.take()}${seen} link=${road}${failed ? ` direct=${failed}` : ""}`;
  }

  /** A line in the local lesson journal about the microphone (see ClientDiag on the server). */
  private diag(what: string, detail = ""): void {
    if (!this.store.current.lessonActive) return;
    this.socket.sendJson({ type: "diag", what, detail: detail.slice(0, DIAG_DETAIL_MAX) });
  }

  /** What the learner said so far, as they pause: transcribed ahead on the server. */
  private onPreview(audio: Float32Array): void {
    if (!this.store.current.lessonActive || this.spokenBeforeLesson || !this.upload.sendsAhead) {
      return;
    }
    const id = this.deps.newId();
    this.aheadId = id;
    this.upload.pushAhead(id, audio, this.bargeIn?.lastOverlap ?? false);
  }

  /** Her reply's first audio came: from the learner's recording sent, by which road. */
  private noteArrival(audio: SpeechAudio, via: string): void {
    const h = audio.header;
    if (this.sentAt === null || h.cue || h.turnId <= this.sentInTurn) return;
    const ms = Math.max(0, Math.round(this.deps.nowMs() - this.sentAt));
    const kb = (audio.pcm16.byteLength / 1024).toFixed(1);
    this.diag("arrive", `ms=${ms} kb=${kb} via=${via}`);
    this.sentAt = null;
  }

  /** Emma's voice started: how long the learner waited for it since they stopped speaking. */
  private heardEmma(): void {
    if (this.waitFrom === null) return;
    const ms = Math.max(0, Math.round(this.deps.nowMs() - this.waitFrom));
    this.diag("wait", `ms=${ms} ahead=${this.waitAhead ? 1 : 0}`);
    this.waitFrom = null;
  }

  private onUtterance(audio: Float32Array, info?: SpeechEndInfo): void {
    const earlyId = info?.sentAhead ? this.aheadId : null;
    this.aheadId = null;
    this.setLearnerTalking(false);
    this.bargeIn?.onSpeechEnd();
    const open = this.socket.isOpen;
    this.diag("vad.end", `s=${(audio.length / 16000).toFixed(2)} open=${open}`);
    const early = this.spokenBeforeLesson;
    this.spokenBeforeLesson = false;
    if (!this.store.current.lessonActive) return;
    if (early) {
      // words said while the lesson was still opening are not an answer to Emma: they were
      // taken as Helen's first answer (journal 2026-12-02 19:29, "What's your name?")
      this.diag("vad.early");
      return;
    }
    this.upload.push(this.deps.newId(), audio, this.bargeIn?.lastOverlap ?? false, earlyId);
    // the wait they feel: from their last word (not from when the detector gave up waiting)
    // to her voice; not measured when she was still talking (they spoke over her)
    this.waitFrom = this.queue?.playing ? null : this.deps.nowMs() - (info?.quietMs ?? 0);
    this.waitAhead = earlyId !== null;
    this.sentAt = this.deps.nowMs();
    this.sentInTurn = this.queue?.activeTurn ?? 0;
    void this.vision?.sendFrame(); // fresh view in case the teacher needs to look
  }

  /** The learner ended the lesson: if the server does not say it ended, it ends here. The
   * server closes its side when this socket goes, so nothing is lost either way. */
  private waitForEnd(): void {
    this.cancelEndWait();
    this.endWait = setTimeout(() => {
      this.endWait = null;
      if (!this.store.current.lessonActive) return;
      this.diag("end.local", `connected=${this.socket.isOpen}`);
      void this.onLessonFinished();
    }, END_WAIT_MS);
  }

  private cancelEndWait(): void {
    if (this.endWait !== null) clearTimeout(this.endWait);
    this.endWait = null;
  }

  private async onLessonFinished(): Promise<void> {
    this.cancelGiveUp();
    this.cancelEndWait();
    if (!this.store.current.lessonActive) return;
    this.stopTicking?.();
    this.stopTicking = null;
    this.deps.layout.root.querySelector(".end-confirm")?.remove();
    this.store.dispatch({ type: "lesson", active: false });
    this.ask = null;
    this.timeLimitS = 0;
    this.talk = null;
    this.aheadId = null;
    this.waitFrom = null;
    this.sentAt = null;
    this.setExam(false); // the chat is the learner's again
    this.queue?.reset();
    this.vision?.disable(); // camera off between lessons
    await this.mic?.pause();
    this.audioStale = true; // the microphone closed: the phone left call mode
  }

  /**
   * A new lesson, its microphone open again: her audio is made anew. On Android the audio made
   * in the last lesson's call mode kept that road and came out of the phone's speaker, quietly,
   * with earphones on (2026-12-03).
   */
  private async renewAudio(): Promise<void> {
    this.audioStale = false;
    const avatar = await this.avatarReady;
    if (!avatar?.renewAudio) return; // nothing to make anew (no character: one plain player)
    this.queue?.reset();
    this.out = null;
    this.queue = null;
    this.bargeIn = null;
    avatar.renewAudio();
  }

  private onSocketClosed(_code: number, willRetry: boolean): void {
    this.queue?.reset();
    this.upload.reset(); // what was on its way is lost with the connection
    void this.mic?.pause();
    if (this.store.current.lessonActive && !willRetry) {
      void this.dropLesson(); // closed for good (not allowed): nothing will come back for it
    } else if (this.store.current.lessonActive && this.giveUp === null) {
      // the lesson waits on the server; the next socket asks for it back (hello.resume)
      this.giveUp = setTimeout(() => {
        this.giveUp = null;
        if (this.store.current.lessonInterrupted) void this.dropLesson();
      }, RESUME_GIVE_UP_MS);
    }
    this.store.dispatch({ type: "connection", value: willRetry ? "connecting" : "disconnected" });
  }

  /** The server's answer after a drop: back in the very same lesson, or it is over. */
  private onResumed(msg: ServerOf<"lesson.resumed">): void {
    this.cancelGiveUp();
    this.diag("lesson.resumed", msg.ok ? `away=${msg.awayS}s` : "over");
    if (!msg.ok) {
      void this.dropLesson();
      return;
    }
    this.store.dispatch({ type: "server", msg });
    if (!document.hidden) void this.mic?.start(); // she speaks next: they are heard again
  }

  /** A lesson cut by a drop could not go on: end it here too and say why. */
  private async dropLesson(): Promise<void> {
    await this.onLessonFinished();
    this.store.dispatch({ type: "localError", code: LESSON_DROPPED, message: LESSON_DROPPED_VI });
  }

  private cancelGiveUp(): void {
    if (this.giveUp !== null) clearTimeout(this.giveUp);
    this.giveUp = null;
  }

  private bindControls(): void {
    const { layout } = this.deps;
    layout.startButton.addEventListener("click", () => void this.toggleLesson());
    layout.doneButton.addEventListener("click", () => this.forceEnd());
    layout.hintButton.addEventListener("click", () => this.askHint());
    layout.hintFab.addEventListener("click", () => this.askHint());
    layout.holdButton.addEventListener("click", () => this.hold.toggle());
    layout.exitButton.addEventListener("click", () => this.deps.onExit?.());
    layout.chatToggle.addEventListener("click", () => this.toggleChat());
    layout.missionClose.addEventListener("click", () => {
      this.missionDismissed = true;
      this.render(this.store.current);
    });
    this.applyChat();
    layout.headphones.addEventListener("change", () => {
      const value = layout.headphones.checked;
      this.store.dispatch({ type: "headphones", value });
      this.updatePrefs({ ...this.prefs, headphones: value });
    });
    layout.denoiseToggle.checked = this.prefs.denoise;
    layout.denoiseToggle.addEventListener("change", () => {
      this.updatePrefs({ ...this.prefs, denoise: layout.denoiseToggle.checked });
      void this.rebuildMic();
    });
    layout.correctionsTab.addEventListener("click", () => this.showTab("corrections"));
    layout.transcriptTab.addEventListener("click", () => this.showTab("transcript"));
    layout.cameraToggle.addEventListener("change", () => {
      if (!layout.cameraToggle.checked) this.vision?.disable();
      else if (this.store.current.lessonActive) void this.startCameraIfWanted();
    });
    document.addEventListener("keydown", (e) => {
      if (!this.visible || e.repeat) return; // shortcuts belong to the call screen
      const t = e.target;
      if (t instanceof HTMLInputElement || t instanceof HTMLSelectElement) return;
      if (t instanceof HTMLTextAreaElement) return;
      if (e.code === "Space") {
        e.preventDefault();
        this.forceEnd();
      } else if (e.key === "d" || e.key === "D") {
        this.store.dispatch({ type: "toggleMetrics" });
      } else if (e.key === "c" || e.key === "C") {
        this.toggleChat();
      }
    });
    // leaving the page (tab closed, app swiped away, page kept in the back-forward cache): the
    // microphone is let go at once, so a page left behind never holds it from the next visit
    window.addEventListener("pagehide", () => {
      const mic = this.mic;
      this.mic = null;
      void mic?.destroy();
    });
    navigator.mediaDevices?.addEventListener?.("devicechange", () => {
      if (!this.store.current.lessonActive) return;
      this.diag("devices", "changed");
      void this.checkHeadset();
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden || !this.visible) this.avatar?.controls.pause();
      else this.avatar?.controls.resume();
      if (!this.store.current.lessonActive) return;
      this.diag(document.hidden ? "page.hidden" : "page.visible");
      if (document.hidden) void this.mic?.pause();
      else if (!this.store.current.lessonInterrupted) void this.mic?.start(); // else: on resume
    });
  }

  /** The learner's voice takes seconds to arrive: the status line says why Emma is slow. */
  private onWeakConnection(weak: boolean): void {
    this.store.dispatch({ type: "slowLink", on: weak });
    // straight first, then the socket; only when the socket is slow and the direct path did not
    // open is the paid TURN relay asked for (once per connection: server turn_when)
    if (weak && this.direct && !this.direct.open && !this.relayAsked) {
      this.relayAsked = true;
      this.socket.sendJson({ type: "rtc.relay" });
      this.diag("relay.asked");
    }
  }

  /**
   * The microphone delivered nothing for a while. If the phone stopped its audio, only a tap
   * can start it again: ask for one (any tap resumes it). Otherwise open the microphone anew.
   */
  private reviveMic(health: MicReport, looks: number): void {
    // a microphone that is gone (taken by another page or app, 2026-12-05: "ended" from the
    // start after a learner left the browser without ending the lesson) only comes back opened
    // anew, whatever state the audio is in
    const gone = health.track === "ended" || health.track === "none";
    if (gone || health.audio === "running" || health.audio === "none") {
      if (looks >= MIC_STUCK_LOOKS) this.tellMicStuck();
      void this.rebuildMic();
      return;
    }
    this.mic?.wake();
    if (looks < DEAD_LOOKS_TO_TELL) return; // woken quietly: it usually was only starting
    if (looks >= MIC_STUCK_LOOKS) {
      this.tellMicStuck();
      void this.rebuildMic(); // waking was not enough
      return;
    }
    this.store.dispatch({
      type: "localError",
      code: MIC_ASLEEP,
      message:
        "Điện thoại đang tạm dừng micro nên Emma chưa nghe được bạn. " +
        "Chạm vào màn hình một lần để bật lại.",
    });
  }

  private tellMicStuck(): void {
    if (this.store.current.error?.code === MIC_STUCK) return;
    this.diag("mic.stuck");
    this.store.dispatch({ type: "localError", code: MIC_STUCK, message: MIC_STUCK_VI });
  }

  /** The microphone was taken away mid-lesson: whatever they were saying is not coming; open
   * it again at once. Left "talking", every answer of hers was cut as if they spoke over her. */
  private onMicLost(): void {
    this.diag("mic.lost", `hidden=${document.hidden}`);
    this.bargeIn?.onMisfire();
    this.setLearnerTalking(false);
    if (this.store.current.lessonActive && !document.hidden) void this.rebuildMic();
  }

  /** No microphone at all during the lesson (opening it again failed, or a page came back). */
  private onMissingMic(looks: number): void {
    if (!this.hadMic) return; // never allowed or never asked: the lesson's own error says so
    if (looks >= MIC_STUCK_LOOKS) this.tellMicStuck();
    if (this.reopening || !this.store.current.lessonActive) return;
    this.reopening = true;
    void (async () => {
      try {
        await this.ensureAudio();
        await this.currentMic()?.start();
      } catch (error) {
        this.diag("mic.reopen_failed", error instanceof Error ? error.message : "unknown");
      } finally {
        this.reopening = false;
      }
    })();
  }

  /**
   * The microphone runs but hears nothing at all. First its audio is woken (a stopped noise
   * filter passes silence); if that goes on, it is opened again once without the noise filter,
   * the part most likely to be stuck.
   */
  private onSilentMic(health: MicReport, looks: number): void {
    this.mic?.wake();
    if (looks !== SILENT_LOOKS_TO_REOPEN || this.reopenedSilentMic) return;
    this.reopenedSilentMic = true;
    this.diag("mic.silent", `reopen filter=${health.filter ?? "?"} track=${health.track ?? "?"}`);
    this.withoutFilter = true;
    void this.rebuildMic();
  }

  /** Recreate the microphone pipeline (e.g. noise filter switched) without ending the lesson. */
  private async rebuildMic(): Promise<void> {
    const old = this.mic;
    if (!old || this.reopening) return;
    this.reopening = true;
    this.mic = null;
    this.bargeIn?.onMisfire(); // a sentence cut by the old microphone never ends
    this.setLearnerTalking(false);
    try {
      await old.destroy();
      if (!this.store.current.lessonActive) return;
      await this.ensureAudio(); // creates a fresh mic with the current preferences
      await this.currentMic()?.start();
    } catch (error) {
      // no microphone now: the next look (mic.none) tries again and tells the learner
      this.diag("mic.reopen_failed", error instanceof Error ? error.message : "unknown");
    } finally {
      this.reopening = false;
    }
  }

  /** Read through a method so TypeScript does not keep the `null` narrowing across awaits. */
  private currentMic(): MicVad | null {
    return this.mic;
  }

  /**
   * Tick "Tai nghe" by itself when the devices' names show a headset (audio/headset.ts), and
   * untick it when that headset goes. Only a change of what was found moves it, so the
   * learner's own choice stands until a device comes or goes.
   */
  private async checkHeadset(): Promise<void> {
    const media = navigator.mediaDevices;
    if (!media?.enumerateDevices) return;
    const found = await headsetInUse(this.mic?.deviceLabel() ?? "", () => media.enumerateDevices());
    if (found === this.headsetFound) return;
    const first = this.headsetFound === null;
    this.headsetFound = found;
    if (first && !found) return; // nothing found: the learner's own choice stands
    if (this.store.current.headphones !== found) {
      this.store.dispatch({ type: "headphones", value: found });
      this.diag("headset", found ? "found" : "gone");
    }
  }

  private updatePrefs(next: Preferences): void {
    this.prefs = next;
    this.deps.savePreferences?.(next);
  }

  private applyBackground(): void {
    const url = BACKGROUNDS[this.prefs.background].url;
    this.deps.layout.backdrop.style.setProperty("--bg-image", `url("${url}")`);
  }

  private showTab(tab: "corrections" | "transcript"): void {
    const { layout } = this.deps;
    const transcript = tab === "transcript";
    layout.captions.hidden = !transcript;
    layout.corrections.hidden = transcript;
    layout.transcriptTab.classList.toggle("active", transcript);
    layout.correctionsTab.classList.toggle("active", !transcript);
    if (transcript) layout.captions.scrollTop = layout.captions.scrollHeight;
  }

  private render(s: UiState): void {
    const { layout } = this.deps;
    renderStatus(layout, s);
    renderTurn(layout, s);
    renderHeadCue(layout, s);
    renderMissionCard(layout, missionCardView(this.mission, s.lessonActive, this.missionDismissed));
    renderProgress(
      layout,
      progressView(this.counts(), this.lessonGoal(), s.lessonActive, this.timeLimitS),
    );
    const canHint = turnInfo(s).canHint && !this.exam;
    layout.hintFab.hidden = !canHint;
    layout.hintFab.disabled = !canHint;
    renderHold(layout.holdButton, holdView(s, this.exam));
    if (this.exam) {
      layout.hintButton.hidden = true;
      layout.hintButton.disabled = true;
    }
    layout.exitButton.hidden = s.lessonActive || !this.deps.onExit;
    layout.correctionsTab.textContent =
      s.corrections.length > 0 ? `Sửa lỗi (${s.corrections.length})` : "Sửa lỗi";
    renderCaptions(layout.captions, s.captions);
    renderCorrections(layout.corrections, s.corrections);
    renderLevel(layout.level, s.level);
    renderMetrics(layout.metrics, s);
  }
}
