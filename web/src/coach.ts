/**
 * Moves the learner between screens: who is learning, home, the call, history. Fetches what a
 * screen needs and hands it to that screen's pure view + render functions.
 */
import { ApiError } from "./api/client";
import type {
  Checkin,
  Game,
  GameSummary,
  Home,
  Lesson,
  LessonDetail,
  Mission,
  Notebook,
  PageMeta,
  Profile,
  ProfileInput,
  Roadmap,
  Rules,
  TrendPoint,
} from "./api/schemas";
import { badgesView, renderBadges } from "./pages/badges";
import { avatarHue, initial } from "./pages/format";
import { HISTORY_PAGE_SIZE, historyView, renderHistory } from "./pages/history";
import { homeView, renderHome } from "./pages/home";
import { lessonDetailView, renderLessonDetail } from "./pages/lesson-detail";
import { notebookView, renderNotebook } from "./pages/notebook";
import { profilesView, renderProfiles } from "./pages/profiles";
import { renderRoadmap, roadmapView, scrollToHere } from "./pages/roadmap";
import { exportFileName, renderSettings, settingsView } from "./pages/settings";
import { parseRoute, type Route, routeHref } from "./router";
import type { LookChoices } from "./ui/app";
import { challengeSheetView, openChallengeSheet } from "./ui/challenge-sheet";
import type { LessonMission } from "./ui/mission-card";
import { renderShell, type ShellElements } from "./ui/shell";
import { ledgerTotal, signed, type XpBarView, xpBarView } from "./ui/xp";

const LOAD_FAILED = "Không tải được dữ liệu. Kiểm tra server rồi thử lại nhé.";
/** While a report is being graded the page checks again this often, this many times. */
export const GRADING_POLL_MS = 5000;
export const GRADING_POLLS = 24;
export const TOAST_MS = 9000;

/** What to tell the learner when opening the app cost XP (missed days). */
export function checkinMessage(result: Checkin): string | null {
  if (result.changes.length === 0) return null;
  const lost = ledgerTotal(result.changes);
  const days = result.changes.length;
  const xp = lost === 0 ? "XP của cấp này đã ở 0 nên không bị trừ thêm" : `${signed(lost)} XP`;
  return `Bạn đã nghỉ ${days} ngày: ${xp}. Học một buổi hôm nay để bắt đầu chuỗi mới nhé!`;
}

export interface CoachApi {
  listProfiles(): Promise<Profile[]>;
  createProfile(input: ProfileInput): Promise<Profile>;
  home(profileId: string): Promise<Home>;
  lessons(
    profileId: string,
    page: number,
    limit: number,
  ): Promise<{ items: Lesson[]; meta: PageMeta }>;
  lesson(lessonId: string): Promise<LessonDetail>;
  evaluate(lessonId: string): Promise<LessonDetail>;
  trend(profileId: string): Promise<TrendPoint[]>;
  roadmap(profileId: string): Promise<Roadmap>;
  practice(profileId: string, skillId: string, type?: string): Promise<Mission>;
  rules(profileId: string, type: string): Promise<Rules>;
  skipMission(profileId: string, missionId: string): Promise<void>;
  restoreMission(profileId: string, missionId: string): Promise<void>;
  notebook(profileId: string): Promise<Notebook>;
  review(profileId: string, what: "words" | "mistakes"): Promise<Mission>;
  game(profileId: string): Promise<Game>;
  checkin(profileId: string): Promise<Checkin>;
  updateProfile(id: string, patch: Partial<ProfileInput>): Promise<Profile>;
  deleteProfile(id: string): Promise<void>;
  exportProfile(id: string): Promise<string>;
}

/** Let the browser save a text file (the export). */
export function saveTextFile(name: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

/** What the call screen needs to know about a mission. */
export function lessonMission(m: Mission): LessonMission {
  return {
    id: m.id,
    type: m.type,
    titleVi: m.titleVi,
    goalVi: m.skillTitleVi ? `Mục tiêu: ${m.skillTitleVi}` : m.whyVi,
  };
}

/** The call screen, as far as navigation is concerned. */
export interface LessonPort {
  setProfile(profileId: string | null): void;
  start(mission?: LessonMission | null): void;
  setVisible(visible: boolean): void;
  isActive(): boolean;
}

export interface CoachDeps {
  readonly shell: ShellElements;
  readonly api: CoachApi;
  readonly lesson: LessonPort;
  readonly nav: { get(): string; set(hash: string): void };
  readonly session: { load(): string | null; save(id: string | null): void };
  readonly now: () => Date;
  readonly later?: (run: () => void, ms: number) => void;
  readonly saveFile?: (name: string, text: string) => void;
  /** A wide screen: the roadmap zigzags further left and right. */
  readonly wide?: () => boolean;
  /** Emma's character and room (kept in this browser). */
  readonly looks?: {
    get(): LookChoices;
    set(kind: "avatar" | "background", id: string): void;
  };
}

function messageOf(error: unknown): string {
  return error instanceof ApiError ? error.messageVi : LOAD_FAILED;
}

export class Coach {
  private profileId: string | null = null;
  private profileName: string | null = null;
  private route: Route = { name: "home" };
  private handledHash: string | null = null;
  private ticket = 0; // only the newest request may render
  private formOpen = false;
  private xp: XpBarView | null = null;
  private readonly checkedIn = new Set<string>(); // missed days are checked once per profile

  constructor(private readonly deps: CoachDeps) {
    deps.shell.profileButton.addEventListener("click", () => this.go({ name: "profiles" }));
    deps.shell.learnButton.addEventListener("click", () => {
      if (this.profileId) void this.confirmFreeTalk();
    });
  }

  start(): void {
    this.profileId = this.deps.session.load();
    this.deps.lesson.setProfile(this.profileId);
    this.show();
    if (this.profileId) void this.checkin(this.profileId);
  }

  /** The address bar changed (back button, a rail link). */
  onHashChange(): void {
    if (this.deps.nav.get() !== this.handledHash) this.show();
  }

  lessonActiveChanged(): void {
    this.paintShell();
  }

  /** The lesson that just ended is stored: show it. */
  lessonSaved(lessonId: string): void {
    this.go({ name: "lessonDetail", id: lessonId });
  }

  /** "Trang chủ" on the call screen. */
  goHome(): void {
    this.go({ name: "home" });
  }

  /** Grading finished: refresh whatever screen shows that lesson. */
  reportReady(lessonId: string): void {
    if (this.profileId) void this.refreshXp(this.profileId);
    const route = this.route;
    if (route.name === "lessonDetail" && route.id === lessonId)
      void this.showLesson(lessonId, 0, true);
    else if (route.name === "home" || route.name === "history") this.show();
  }

  private go(route: Route): void {
    const href = routeHref(route);
    if (this.deps.nav.get() !== href) this.deps.nav.set(href);
    this.show();
  }

  private show(): void {
    const wanted = parseRoute(this.deps.nav.get());
    if (this.deps.lesson.isActive() && wanted.name !== "lesson") {
      this.go({ name: "lesson" }); // mid-lesson: stay on the call until it ends
      return;
    }
    if (this.profileId === null && wanted.name !== "profiles") {
      this.go({ name: "profiles" });
      return;
    }
    this.handledHash = this.deps.nav.get();
    this.route = wanted;
    this.ticket += 1;
    this.paintShell();
    this.deps.lesson.setVisible(wanted.name === "lesson");
    const profileId = this.profileId ?? "";
    switch (wanted.name) {
      case "profiles":
        this.formOpen = false;
        void this.showProfiles();
        return;
      case "home":
        void this.showHome(profileId);
        return;
      case "history":
        void this.showHistory(profileId, 1);
        return;
      case "roadmap":
        void this.showRoadmap(profileId);
        return;
      case "badges":
        void this.showBadges(profileId);
        return;
      case "notebook":
        void this.showNotebook(profileId);
        return;
      case "settings":
        void this.showSettings(profileId);
        return;
      case "lessonDetail":
        void this.showLesson(wanted.id, GRADING_POLLS);
        return;
      case "lesson":
        return;
    }
  }

  private paintShell(): void {
    const name = this.profileName;
    renderShell(this.deps.shell, {
      route: this.route.name,
      profileName: this.route.name === "profiles" ? null : name,
      profileInitial: name ? initial(name) : "",
      profileHue: name ? avatarHue(name) : 0,
      lessonActive: this.deps.lesson.isActive(),
      xp: this.xp,
    });
  }

  private async load<T>(
    fetcher: () => Promise<T>,
    render: (data: T | null, error: string | null) => void,
    quiet = false, // refresh in place: keep what is shown until the answer arrives
  ) {
    this.ticket += 1; // every request gets its own ticket: an older answer never wins
    const ticket = this.ticket;
    if (!quiet) render(null, null);
    try {
      const data = await fetcher();
      if (ticket === this.ticket) render(data, null);
    } catch (error) {
      if (ticket !== this.ticket) return;
      if (error instanceof ApiError && error.code === "not_found" && this.route.name === "home") {
        this.forgetProfile(); // the saved profile was deleted
        return;
      }
      render(null, messageOf(error));
    }
  }

  private setXp(game: GameSummary | null): void {
    this.xp = game ? xpBarView(game) : null;
    this.paintShell();
  }

  private async refreshXp(profileId: string): Promise<void> {
    try {
      this.setXp((await this.deps.api.game(profileId)).summary);
    } catch {
      // the rail keeps the old numbers
    }
  }

  private async checkin(profileId: string): Promise<void> {
    if (this.checkedIn.has(profileId)) return;
    this.checkedIn.add(profileId);
    try {
      const result = await this.deps.api.checkin(profileId);
      if (profileId !== this.profileId) return;
      this.setXp(result.game);
      const message = checkinMessage(result);
      if (message) this.toast(message);
      if (result.changes.length > 0 && this.route.name === "home") this.show();
    } catch {
      this.checkedIn.delete(profileId); // try again next time
    }
  }

  private toast(text: string, action?: { label: string; run: () => void }): void {
    const box = this.deps.shell.toast;
    box.textContent = text;
    if (action) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "toast-action";
      button.textContent = action.label;
      button.addEventListener("click", () => {
        box.hidden = true;
        action.run();
      });
      box.append(button);
    }
    box.hidden = false;
    const later = this.deps.later ?? ((run, ms) => window.setTimeout(run, ms));
    later(() => {
      if (box.textContent?.startsWith(text)) box.hidden = true;
    }, TOAST_MS);
  }

  private forgetProfile(): void {
    this.profileId = null;
    this.profileName = null;
    this.xp = null;
    this.deps.session.save(null);
    this.deps.lesson.setProfile(null);
    this.go({ name: "profiles" });
  }

  private choose(profile: Profile): void {
    this.profileId = profile.id;
    this.profileName = profile.name;
    this.deps.session.save(profile.id);
    this.deps.lesson.setProfile(profile.id);
    this.xp = null;
    this.go({ name: "home" });
    void this.checkin(profile.id);
  }

  private startLesson(mission: LessonMission | null = null): void {
    this.go({ name: "lesson" });
    this.deps.lesson.start(mission);
  }

  private async showProfiles(error: string | null = null): Promise<void> {
    let known: Profile[] | null = null;
    const paint = (profiles: Profile[] | null, failed: string | null) => {
      known = profiles ?? known;
      const vm = profilesView(known, { formOpen: this.formOpen, error: failed });
      renderProfiles(this.deps.shell.page, vm, {
        onPick: (id) => {
          const picked = known?.find((p) => p.id === id);
          if (picked) this.choose(picked);
        },
        onCreate: (input) => void this.createProfile(input),
        onOpenForm: () => {
          this.formOpen = true;
          paint(known, null);
        },
        onCancelForm: () => {
          this.formOpen = false;
          paint(known, null);
        },
        onRetry: () => void this.showProfiles(),
      });
    };
    await this.load(
      () => this.deps.api.listProfiles(),
      (data, failed) => paint(data, failed ?? error),
    );
  }

  private async createProfile(input: ProfileInput): Promise<void> {
    try {
      this.choose(await this.deps.api.createProfile(input));
    } catch (error) {
      this.formOpen = true;
      await this.showProfiles(messageOf(error));
    }
  }

  private async showHome(profileId: string): Promise<void> {
    await this.load(
      () => this.deps.api.home(profileId),
      (home, error) => {
        if (home && home.profile.name !== this.profileName) {
          this.profileName = home.profile.name;
          this.paintShell();
        }
        if (home?.game) this.setXp(home.game);
        renderHome(this.deps.shell.page, homeView(home, this.deps.now(), error), {
          onStart: () =>
            void this.confirmFreeTalk(home?.totalLessons === 0 ? "Gặp Emma lần đầu" : undefined),
          onStartTopic: (id) => {
            const picked = home?.suggestions.find((m) => m.id === id);
            if (picked) void this.confirmChallenge(picked);
          },
          onSkipTopic: (id) => void this.skipTopic(profileId, id),
          onOpenLesson: (id) => this.go({ name: "lessonDetail", id }),
          onSeeAll: () => this.go({ name: "history" }),
          onRetry: () => void this.showHome(profileId),
          onRoadmap: () => this.go({ name: "roadmap" }),
          onSetGoal: () => this.go({ name: "settings" }),
        });
      },
    );
  }

  private async showSettings(profileId: string, notice = ""): Promise<void> {
    let current: Profile | null = null;
    const paint = (profile: Profile | null, error: string | null, note = "") => {
      current = profile ?? current;
      const looks = this.deps.looks?.get() ?? null;
      renderSettings(this.deps.shell.page, settingsView(current, error, note, looks), {
        onLook: (kind, id) => this.deps.looks?.set(kind, id),
        onSave: (input) => void this.saveProfile(profileId, input, (e) => paint(current, e)),
        onExport: () => void this.exportProfile(current, (e) => paint(current, e)),
        onDelete: () => void this.deleteProfile(profileId, (e) => paint(current, e)),
        onRetry: () => void this.showSettings(profileId),
      });
    };
    await this.load(
      async () => (await this.deps.api.home(profileId)).profile,
      (profile, error) => paint(profile, error, notice),
    );
  }

  private async saveProfile(
    profileId: string,
    input: ProfileInput,
    failed: (error: string) => void,
  ): Promise<void> {
    try {
      const saved = await this.deps.api.updateProfile(profileId, input);
      this.profileName = saved.name;
      this.paintShell();
      await this.showSettings(profileId, "Đã lưu thay đổi.");
    } catch (error) {
      failed(messageOf(error));
    }
  }

  private async exportProfile(
    profile: Profile | null,
    failed: (error: string) => void,
  ): Promise<void> {
    if (profile === null) return;
    try {
      const text = await this.deps.api.exportProfile(profile.id);
      (this.deps.saveFile ?? saveTextFile)(exportFileName(profile, this.deps.now()), text);
    } catch (error) {
      failed(messageOf(error));
    }
  }

  private async deleteProfile(profileId: string, failed: (error: string) => void): Promise<void> {
    try {
      await this.deps.api.deleteProfile(profileId);
      this.checkedIn.delete(profileId);
      this.forgetProfile();
    } catch (error) {
      failed(messageOf(error));
    }
  }

  private async showBadges(profileId: string): Promise<void> {
    await this.load(
      () => this.deps.api.game(profileId),
      (game, error) => {
        if (game) this.setXp(game.summary);
        renderBadges(this.deps.shell.page, badgesView(game, this.deps.now(), error), {
          onRetry: () => void this.showBadges(profileId),
        });
      },
    );
  }

  private async skipTopic(profileId: string, missionId: string): Promise<void> {
    try {
      await this.deps.api.skipMission(profileId, missionId);
      this.toast("Đã bỏ qua chủ đề.", {
        label: "Hoàn tác",
        run: () => void this.restoreTopic(profileId, missionId),
      });
    } catch {
      // already gone: reloading shows the current suggestions anyway
    }
    await this.showHome(profileId);
  }

  private async restoreTopic(profileId: string, missionId: string): Promise<void> {
    try {
      await this.deps.api.restoreMission(profileId, missionId);
    } catch {
      // nothing to undo any more
    }
    if (this.route.name === "home") await this.showHome(profileId);
  }

  private async showNotebook(profileId: string): Promise<void> {
    await this.load(
      () => this.deps.api.notebook(profileId),
      (book, error) =>
        renderNotebook(this.deps.shell.page, notebookView(book, error), {
          onReview: (what) => void this.review(profileId, what),
          onRetry: () => void this.showNotebook(profileId),
        }),
    );
  }

  private async review(profileId: string, what: "words" | "mistakes"): Promise<void> {
    try {
      await this.confirmChallenge(await this.deps.api.review(profileId, what));
    } catch (error) {
      this.toast(messageOf(error));
    }
  }

  private async showRoadmap(profileId: string): Promise<void> {
    let data: Roadmap | null = null;
    const paint = (roadmap: Roadmap | null, error: string | null, selected: string | null) => {
      data = roadmap ?? data;
      const wide = this.deps.wide?.() ?? false;
      renderRoadmap(this.deps.shell.page, roadmapView(data, error, selected, wide), {
        onSelect: (id) => paint(data, null, id),
        onClose: () => paint(data, null, null),
        onPractice: (id, type) =>
          void this.practise(profileId, id, type, (e) => paint(data, e, id)),
        onRetry: () => void this.showRoadmap(profileId),
      });
    };
    await this.load(
      () => this.deps.api.roadmap(profileId),
      (roadmap, error) => {
        paint(roadmap, error, null);
        if (roadmap) scrollToHere(this.deps.shell.page);
      },
    );
  }

  private async practise(
    profileId: string,
    skillId: string,
    type: string | undefined,
    failed: (error: string) => void,
  ): Promise<void> {
    try {
      await this.confirmChallenge(await this.deps.api.practice(profileId, skillId, type));
    } catch (error) {
      failed(messageOf(error));
    }
  }

  /** Free talk has XP rules too: show them, then start on "Bắt đầu". */
  private async confirmFreeTalk(title = "Nói tự do"): Promise<void> {
    const profileId = this.profileId;
    if (profileId === null) return;
    let rules: Rules | null = null;
    try {
      rules = await this.deps.api.rules(profileId, "free");
    } catch {
      rules = null;
    }
    if (rules === null) {
      this.startLesson();
      return;
    }
    const brief = { type: "free_talk", title, why: "Trò chuyện về bất cứ điều gì bạn muốn." };
    openChallengeSheet(this.deps.shell.root, challengeSheetView(brief, rules), () =>
      this.startLesson(),
    );
  }

  /** Every challenge starts with its rules on screen; "Bắt đầu" there starts the lesson. */
  private async confirmChallenge(mission: Mission): Promise<void> {
    const profileId = this.profileId;
    if (profileId === null) return;
    let rules: Rules | null = null;
    try {
      rules = await this.deps.api.rules(profileId, mission.type);
    } catch {
      rules = null; // no rules to show: start anyway rather than block the learner
    }
    if (rules === null) {
      this.startLesson(lessonMission(mission));
      return;
    }
    const brief = { type: mission.type, title: mission.titleVi, why: mission.whyVi };
    openChallengeSheet(this.deps.shell.root, challengeSheetView(brief, rules), () =>
      this.startLesson(lessonMission(mission)),
    );
  }

  private async showHistory(profileId: string, page: number): Promise<void> {
    const fetchAll = async () => {
      const [list, trend] = await Promise.all([
        this.deps.api.lessons(profileId, page, HISTORY_PAGE_SIZE),
        page === 1 ? this.deps.api.trend(profileId).catch(() => []) : Promise.resolve([]),
      ]);
      return { list, trend };
    };
    await this.load(fetchAll, (data, error) =>
      renderHistory(
        this.deps.shell.page,
        historyView(data?.list ?? null, this.deps.now(), error, data?.trend ?? []),
        {
          onOpenLesson: (id) => this.go({ name: "lessonDetail", id }),
          onPage: (next) => void this.showHistory(profileId, next),
          onRetry: () => void this.showHistory(profileId, page),
        },
      ),
    );
  }

  private async showLesson(lessonId: string, polls = 0, quiet = false): Promise<void> {
    await this.load(
      () => this.deps.api.lesson(lessonId),
      (detail, error) => {
        if (quiet && error) return; // a failed background check keeps the page as it is
        this.paintLesson(lessonId, detail, error);
        if (detail?.lesson.status === "recorded" && polls > 0) this.pollLesson(lessonId, polls);
      },
      quiet,
    );
  }

  private paintLesson(lessonId: string, detail: LessonDetail | null, error: string | null): void {
    renderLessonDetail(this.deps.shell.page, lessonDetailView(detail, this.deps.now(), error), {
      onBack: () => this.go({ name: "history" }),
      onStart: () => void this.confirmFreeTalk(),
      onRetry: () => void this.showLesson(lessonId),
      onRegrade: () => void this.regrade(lessonId),
      onHome: () => this.go({ name: "home" }),
    });
  }

  /** Still being graded: look again in a moment, as long as the learner stays on this page. */
  private pollLesson(lessonId: string, polls: number): void {
    const ticket = this.ticket;
    const later = this.deps.later ?? ((run, ms) => window.setTimeout(run, ms));
    later(() => {
      if (ticket === this.ticket) void this.showLesson(lessonId, polls - 1, true);
    }, GRADING_POLL_MS);
  }

  private async regrade(lessonId: string): Promise<void> {
    await this.load(
      () => this.deps.api.evaluate(lessonId),
      (detail, error) => {
        if (detail || error) this.paintLesson(lessonId, detail, error);
      },
    );
  }
}
