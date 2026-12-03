/**
 * Moves the learner between screens: who is learning, home, the call, history. Fetches what a
 * screen needs and hands it to that screen's pure view + render functions.
 */
import { ApiError, LEDGER_PAGE, NOTEBOOK_PAGE } from "./api/client";
import type { WalletEvent } from "./api/course-schemas";
import type {
  Checkin,
  ExamKind,
  FreeTalk,
  Game,
  GameSummary,
  Home,
  LedgerEntry,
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
import { checkinMessage, lessonMission, saveTextFile } from "./coach-helpers";
import { type CourseApi, type CourseFlowDeps, courseActions, showSettledOnce } from "./course-flow";
import { badgesView, renderBadges } from "./pages/badges";
import { avatarHue, initial } from "./pages/format";
import { HISTORY_PAGE_SIZE, historyView, renderHistory } from "./pages/history";
import { homeView, renderHome } from "./pages/home";
import { lessonDetailView, renderLessonDetail } from "./pages/lesson-detail";
import { notebookView, renderNotebook } from "./pages/notebook";
import { profilesView, renderProfiles } from "./pages/profiles";
import { renderRoadmap, roadmapView, scrollToHere } from "./pages/roadmap";
import { exportFileName, renderSettings, settingsView } from "./pages/settings";
import { renderWallet, walletView } from "./pages/wallet";
import { parseRoute, type Route, routeHref } from "./router";
import { challengeSheetView, openChallengeSheet } from "./ui/challenge-sheet";
import { decliningMessage, EXAM_NOT_OPEN, isExamKind } from "./ui/exams";
import type { LessonMission } from "./ui/mission-card";
import { renderShell, type ShellElements } from "./ui/shell";
import { type XpBarView, xpBarView } from "./ui/xp";

export { checkinMessage, lessonMission, saveTextFile };

const LOAD_FAILED = "Không tải được dữ liệu. Kiểm tra server rồi thử lại nhé.";
/** While a report is being graded the page checks again this often, this many times. */
export const GRADING_POLL_MS = 5000;
export const GRADING_POLLS = 24;
export const TOAST_MS = 9000;

export interface CoachApi extends CourseApi {
  listProfiles(): Promise<Profile[]>;
  createProfile(input: ProfileInput): Promise<Profile>;
  home(profileId: string): Promise<Home>;
  buyFreeTalk(profileId: string): Promise<FreeTalk>;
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
  rules(profileId: string, type: string, missionId?: string): Promise<Rules>;
  /** Open an exam as a mission; no skill: the placement test. */
  openExam(profileId: string, kind: ExamKind): Promise<Mission>;
  skipMission(profileId: string, missionId: string): Promise<void>;
  restoreMission(profileId: string, missionId: string): Promise<void>;
  notebook(profileId: string, limit?: number): Promise<Notebook>;
  /** Emma's English voice for a word or sentence (optional: the browser's voice otherwise). */
  speak?(text: string): Promise<Blob>;
  review(profileId: string, what: "words" | "mistakes"): Promise<Mission>;
  game(profileId: string, limit?: number, offset?: number): Promise<Game>;
  checkin(profileId: string): Promise<Checkin>;
  updateProfile(id: string, patch: Partial<ProfileInput>): Promise<Profile>;
  deleteProfile(id: string): Promise<void>;
  exportProfile(id: string): Promise<string>;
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
  /** This browser's storage (which course statements were already shown). */
  readonly store?: Storage | null;
  /** The admin page (drawn by pages/admin.ts) and the lesson rating (ui/rating.ts). */
  readonly admin?: () => void;
  readonly rating?: { open(lessonId: string): void; stars(lessonId: string): number | undefined };
}

/** Said when an admin, looking at a learner's profile, presses something that would change it. */
export const READ_ONLY_NOTE =
  "Bạn đang xem hồ sơ của học viên để hỗ trợ: chỉ xem được, không thay đổi được gì.";

/** An admin looking at another account's learner (support view); their own profile waits. */
interface SupportView {
  readonly ownId: string | null;
  readonly name: string;
}

const NOT_ENOUGH_CREDIT =
  "Ví không đủ credit để mua thêm giờ tán gẫu. Bạn vẫn học nhiệm vụ được bình thường.";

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
  private balance: number | null = null;
  private readonly checkedIn = new Set<string>(); // missed days are checked once per profile
  private support: SupportView | null = null;

  constructor(private readonly deps: CoachDeps) {
    deps.shell.learnButton.addEventListener("click", () => {
      if (this.profileId) void this.confirmFreeTalk();
    });
    deps.shell.supportExit.addEventListener("click", () => this.exitSupport());
  }

  /**
   * An admin opens a learner's profile from the admin page, to see what they see and help.
   * Only reading: the server refuses any change, and the buttons that would make one say so.
   * Nothing is saved in this browser: a reload comes back to the admin's own profile.
   */
  viewProfile(profileId: string, name: string): void {
    if (this.deps.lesson.isActive()) return;
    this.support = { ownId: this.support?.ownId ?? this.profileId, name };
    this.profileId = profileId;
    this.profileName = name;
    this.xp = null;
    this.balance = null;
    this.go({ name: "home" });
  }

  /** Back to the admin's own profile and to the admin page. */
  exitSupport(): void {
    const view = this.support;
    if (view === null) return;
    this.support = null;
    this.profileId = view.ownId;
    this.profileName = null;
    this.xp = null;
    this.balance = null;
    this.go({ name: "admin" });
    if (view.ownId) void this.restore(view.ownId);
  }

  /** In the support view: say that nothing can be changed, and do nothing. */
  private readOnly(): boolean {
    if (this.support === null) return false;
    this.toast(READ_ONLY_NOTE);
    return true;
  }

  start(): void {
    this.profileId = this.deps.session.load();
    this.deps.lesson.setProfile(this.profileId);
    this.show();
    if (this.profileId) {
      if (this.route.name !== "home") void this.restore(this.profileId); // home loads it anyway
      void this.checkin(this.profileId);
    }
  }

  /** Opened (or reloaded) on a page other than home: the top bar still needs the learner's
   * name, level and credit, so ask for them once. */
  private async restore(profileId: string): Promise<void> {
    if (this.profileName !== null) return;
    try {
      const home = await this.deps.api.home(profileId);
      if (profileId !== this.profileId || this.profileName !== null) return;
      this.profileName = home.profile.name;
      if (home.balance !== null) this.balance = home.balance;
      if (home.game) this.xp = xpBarView(home.game);
      this.paintShell();
    } catch {
      // the page itself shows what went wrong; the top bar fills in on the next load
    }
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
    if (this.profileId === null && wanted.name !== "profiles" && wanted.name !== "admin") {
      this.go({ name: "profiles" });
      return;
    }
    // looking at a learner: no lesson, no settings, no switching profiles in their name
    const changes = wanted.name === "lesson" || wanted.name === "settings";
    if (this.support !== null && (changes || wanted.name === "profiles")) {
      if (wanted.name === "profiles") this.exitSupport();
      else this.go({ name: "home" });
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
      case "wallet":
        void this.showWallet(profileId);
        return;
      case "admin":
        this.deps.admin?.();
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
      balance: this.balance,
      support: this.support?.name ?? null,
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
      const message = [checkinMessage(result), decliningMessage(result)]
        .filter((text): text is string => text !== null)
        .join(" ");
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
    if (this.readOnly()) return;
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

  /**
   * The home page; `olderXp` are lines of the XP book already brought by "Xem thêm" (beyond
   * the newest ones the home answer carries) and `moreXp` whether still older ones wait
   * (null: as the home answer says). With older lines the page is refreshed in place: drawn
   * as "loading" first it collapsed, and the learner was thrown back to its top.
   */
  private async showHome(
    profileId: string,
    olderXp: readonly LedgerEntry[] = [],
    moreXp: boolean | null = null,
  ): Promise<void> {
    await this.load(
      () => this.deps.api.home(profileId),
      (home, error) => {
        if (home && home.profile.name !== this.profileName) {
          this.profileName = home.profile.name;
          this.paintShell();
        }
        if (home?.game) this.setXp(home.game);
        if (home && home.balance !== null) this.setBalance(home.balance);
        const shown = home
          ? {
              ...home,
              ledger: [...home.ledger, ...olderXp],
              ledgerMore: moreXp ?? home.ledgerMore,
            }
          : null;
        renderHome(this.deps.shell.page, homeView(shown, this.deps.now(), error), {
          onMoreXp: () => void this.moreHomeXp(profileId, olderXp, shown?.ledger.length ?? 0),
          course: courseActions(profileId, home?.course ?? null, this.flow(profileId)),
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
          onPlacement: () => void this.startExam(profileId, "placement"),
          onEnroll: () => courseActions(profileId, null, this.flow(profileId)).onRegister(),
          onBuyFreeTalk: () => void this.buyFreeTalk(profileId),
          onBreakthrough: () => void this.startExam(profileId, "breakthrough"),
        });
        if (home && home.course === null && home.balance !== null) {
          void showSettledOnce(
            this.deps.shell.page,
            profileId,
            this.deps.api,
            this.deps.store ?? null,
          );
        }
      },
      moreXp !== null,
    );
  }

  /** More free talk for today from the wallet, then the home page again (its button chats). */
  private async buyFreeTalk(profileId: string): Promise<void> {
    if (this.readOnly()) return;
    try {
      await this.deps.api.buyFreeTalk(profileId);
    } catch (error) {
      // refused by the server: the wallet does not cover it
      const short = error instanceof ApiError && error.status === 422;
      this.toast(short ? NOT_ENOUGH_CREDIT : messageOf(error));
      return;
    }
    await this.showHome(profileId);
  }

  /** "Xem thêm" under the home page's XP history: the next older lines, then draw again. */
  private async moreHomeXp(
    profileId: string,
    older: readonly LedgerEntry[],
    shown: number,
  ): Promise<void> {
    try {
      const page = (await this.deps.api.game(profileId, LEDGER_PAGE, shown)).ledger;
      await this.showHome(profileId, [...older, ...page], page.length >= LEDGER_PAGE);
    } catch {
      // the lines already shown stay, and so does the button
      await this.showHome(profileId, older, true);
    }
  }

  private setBalance(balance: number): void {
    this.balance = balance;
    this.paintShell();
  }

  private flow(profileId: string): CourseFlowDeps {
    return {
      host: this.deps.shell.root,
      api: this.deps.api,
      toast: (text) => this.toast(text),
      refresh: () => {
        if (this.route.name === "home") void this.showHome(profileId);
      },
      startMission: (mission) => void this.confirmChallenge(mission),
      readOnly: () => this.readOnly(),
    };
  }

  /** The wallet; `earlier` are the ledger lines already shown ("Xem thêm"). */
  private async showWallet(
    profileId: string,
    earlier: readonly WalletEvent[] = [],
    openId: string | null = null,
  ): Promise<void> {
    const api = this.deps.api;
    if (!api.wallet || !api.courses) return;
    const last = earlier[earlier.length - 1]?.id;
    const fetchAll = async () => {
      const [wallet, courses] = await Promise.all([
        api.wallet?.(profileId, last) ?? Promise.reject(new Error("no wallet")),
        api.courses?.(profileId) ?? Promise.reject(new Error("no courses")),
      ]);
      return { wallet: { ...wallet, events: [...earlier, ...wallet.events] }, courses };
    };
    await this.load(
      fetchAll,
      (data, error) => {
        if (data) this.setBalance(data.wallet.balance);
        const vm = walletView(data?.wallet ?? null, data?.courses ?? null, error, openId);
        renderWallet(this.deps.shell.page, vm, {
          onMore: () => void this.showWallet(profileId, data?.wallet.events ?? earlier),
          onOpenCourse: (id) => void this.showWallet(profileId, [], id),
          onRetry: () => void this.showWallet(profileId, earlier, openId),
        });
      },
      earlier.length > 0,
    );
  }

  private async showSettings(profileId: string, notice = ""): Promise<void> {
    let current: Profile | null = null;
    let locked = false;
    const paint = (profile: Profile | null, error: string | null, note = "") => {
      current = profile ?? current;
      const vm = settingsView(current, error, note, locked);
      renderSettings(this.deps.shell.page, vm, {
        onSave: (input) => void this.saveProfile(profileId, input, (e) => paint(current, e)),
        onExport: () => void this.exportProfile(current, (e) => paint(current, e)),
        onDelete: () => void this.deleteProfile(profileId, (e) => paint(current, e)),
        onRetry: () => void this.showSettings(profileId),
      });
    };
    await this.load(
      async () => {
        const home = await this.deps.api.home(profileId);
        locked = home.course !== null;
        return home.profile;
      },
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

  /** Badges and the XP ledger; `earlier` are the ledger lines already shown ("Xem thêm"). */
  private async showBadges(profileId: string, earlier: readonly LedgerEntry[] = []): Promise<void> {
    await this.load(
      () => this.deps.api.game(profileId, LEDGER_PAGE, earlier.length),
      (game, error) => {
        if (game) this.setXp(game.summary);
        const all = game ? { ...game, ledger: [...earlier, ...game.ledger] } : null;
        const more = (game?.ledger.length ?? 0) >= LEDGER_PAGE;
        renderBadges(this.deps.shell.page, badgesView(all, this.deps.now(), error, more), {
          onRetry: () => void this.showBadges(profileId, earlier),
          onMore: () => void this.showBadges(profileId, all?.ledger ?? earlier),
        });
      },
      earlier.length > 0,
    );
  }

  private async skipTopic(profileId: string, missionId: string): Promise<void> {
    if (this.readOnly()) return;
    try {
      await this.deps.api.skipMission(profileId, missionId);
      this.toast("Đã bỏ qua nhiệm vụ. Thiếu một nhiệm vụ thì hôm nay không có thưởng đủ bộ.", {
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

  private async showNotebook(profileId: string, limit = NOTEBOOK_PAGE): Promise<void> {
    await this.load(
      () => this.deps.api.notebook(profileId, limit),
      (book, error) =>
        renderNotebook(this.deps.shell.page, notebookView(book, error), {
          onReview: (what) => void this.review(profileId, what),
          onRetry: () => void this.showNotebook(profileId, limit),
          onMore: () => void this.showNotebook(profileId, limit + NOTEBOOK_PAGE),
          voice: (text) =>
            this.deps.api.speak ? this.deps.api.speak(text) : Promise.reject(new Error("no voice")),
        }),
      limit > NOTEBOOK_PAGE, // more of the same page: keep it on screen while loading
    );
  }

  private async review(profileId: string, what: "words" | "mistakes"): Promise<void> {
    if (this.readOnly()) return;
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
    if (this.readOnly()) return;
    try {
      await this.confirmChallenge(await this.deps.api.practice(profileId, skillId, type));
    } catch (error) {
      failed(messageOf(error));
    }
  }

  /** Open an exam (placement or breakthrough) and show its rules; "Bắt đầu" starts it. */
  private async startExam(profileId: string, kind: ExamKind): Promise<void> {
    if (this.readOnly()) return;
    try {
      await this.confirmChallenge(await this.deps.api.openExam(profileId, kind));
    } catch (error) {
      // 422: it is not open (just taken, or waiting after a failed try): show what is true now
      const refused = error instanceof ApiError && error.status === 422;
      this.toast(refused ? EXAM_NOT_OPEN : messageOf(error));
      if (refused && this.route.name === "home") await this.showHome(profileId);
    }
  }

  /** Free talk has XP rules too: show them, then start on "Bắt đầu". */
  private async confirmFreeTalk(title = "Nói tự do"): Promise<void> {
    if (this.readOnly()) return;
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

  /** Every mission starts with its rules on screen; "Bắt đầu" there starts the lesson. */
  private async confirmChallenge(mission: Mission): Promise<void> {
    if (this.readOnly()) return;
    const profileId = this.profileId;
    if (profileId === null) return;
    let rules: Rules | null = null;
    try {
      // an exam has its own rules: ask for the rules of this very mission
      rules = isExamKind(mission.kind)
        ? await this.deps.api.rules(profileId, mission.type, mission.id)
        : await this.deps.api.rules(profileId, mission.type);
    } catch {
      rules = null; // no rules to show: start anyway rather than block the learner
    }
    if (rules === null) {
      this.startLesson(lessonMission(mission));
      return;
    }
    const brief = {
      type: mission.type,
      title: mission.titleVi,
      why: mission.whyVi,
      xp: mission.xp,
      kind: mission.kind,
    };
    openChallengeSheet(this.deps.shell.root, challengeSheetView(brief, rules), () =>
      this.startLesson(lessonMission(mission)),
    );
  }

  /** History; `earlier` are the lessons already shown, `trend` the chart drawn with them. */
  private async showHistory(
    profileId: string,
    page: number,
    earlier: readonly Lesson[] = [],
    shownTrend: readonly TrendPoint[] = [],
  ): Promise<void> {
    const fetchAll = async () => {
      const [list, trend] = await Promise.all([
        this.deps.api.lessons(profileId, page, HISTORY_PAGE_SIZE),
        page === 1 ? this.deps.api.trend(profileId).catch(() => []) : Promise.resolve(shownTrend),
      ]);
      return { list: { ...list, items: [...earlier, ...list.items] }, trend };
    };
    await this.load(
      fetchAll,
      (data, error) =>
        renderHistory(
          this.deps.shell.page,
          historyView(data?.list ?? null, this.deps.now(), error, data?.trend ?? []),
          {
            onOpenLesson: (id) => this.go({ name: "lessonDetail", id }),
            onPage: (next) =>
              void this.showHistory(profileId, next, data?.list.items ?? earlier, data?.trend),
            onRetry: () => void this.showHistory(profileId, page, earlier, shownTrend),
          },
        ),
      earlier.length > 0,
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
      voice: (text) =>
        this.deps.api.speak ? this.deps.api.speak(text) : Promise.reject(new Error("no voice")),
      // only the learner rates their own lesson: not an admin looking at it
      rating:
        this.support === null && this.deps.rating
          ? {
              stars: this.deps.rating.stars(lessonId),
              open: () => this.deps.rating?.open(lessonId),
            }
          : undefined,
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
    if (this.readOnly()) return;
    await this.load(
      () => this.deps.api.evaluate(lessonId),
      (detail, error) => {
        if (detail || error) this.paintLesson(lessonId, detail, error);
      },
    );
  }
}
