import { describe, expect, it, vi } from "vitest";
import { LOCAL_ME } from "../../src/api/account-schema";
import type { Home, Lesson, LessonDetail, Profile } from "../../src/api/schemas";
import { avatarHue, dateText, durationText, initial } from "../../src/pages/format";
import { historyView, renderHistory } from "../../src/pages/history";
import { greetingFor, homeView, renderHome } from "../../src/pages/home";
import { lessonDetailView, renderLessonDetail, shortSummary } from "../../src/pages/lesson-detail";
import { profilesView, readProfileForm, renderProfiles } from "../../src/pages/profiles";
import { setAccount } from "../../src/state/account";
import { el } from "../../src/ui/dom";
import { activeLink, buildShell, renderShell } from "../../src/ui/shell";

const NOW = new Date(2026, 11, 2, 20, 30);
const kiet: Profile = {
  id: "p1",
  name: "Kiệt",
  kind: "adult",
  occupation: "engineer",
  interests: "",
  dailyGoalMin: 10,
  cefr: "B1",
  createdAt: "2026-12-01T00:00:00+00:00",
  keepAudio: false,
  goalCefr: null,
  goalMonths: 4,
  commitDays: 5,
};
const lesson = (id: string, patch: Partial<Lesson> = {}): Lesson => ({
  id,
  profileId: "p1",
  startedAt: new Date(2026, 11, 2, 9, 5).toISOString(),
  endedAt: null,
  durationS: 605,
  status: "recorded",
  learnerTurns: 12,
  learnerSeconds: 200,
  overall: null,
  speaking: null,
  listening: null,
  summaryVi: null,
  focusVi: [],
  parts: {},
  recap: "You talked about AWS.",
  cefr: "B1",
  ...patch,
});
const noop = () => undefined;

describe("formatters", () => {
  it("writes durations and dates the way a person would", () => {
    expect(durationText(42)).toBe("42 giây");
    expect(durationText(605)).toBe("10 phút");
    expect(durationText(100)).toBe("2 phút");
    expect(durationText(-3)).toBe("0 giây");
    expect(dateText(new Date(2026, 11, 2, 9, 5).toISOString(), NOW)).toBe("Hôm nay 09:05");
    expect(dateText(new Date(2026, 11, 1, 23, 59).toISOString(), NOW)).toBe("Hôm qua 23:59");
    expect(dateText(new Date(2026, 10, 30, 20, 30).toISOString(), NOW)).toBe("30/11 20:30");
    expect(dateText("nonsense", NOW)).toBe("");
  });

  it("gives each name a stable face", () => {
    expect(initial("  kiệt")).toBe("K");
    expect(initial("")).toBe("?");
    expect(avatarHue("Kiet")).toBe(avatarHue("Kiet"));
    expect(avatarHue("Kiet")).toBeGreaterThanOrEqual(0);
    expect(avatarHue("Helen")).toBeLessThan(360);
  });
});

describe("who is learning", () => {
  it("shows the form alone when nobody has a profile yet", () => {
    const vm = profilesView([], { formOpen: false, error: null });
    expect(vm).toMatchObject({ state: "ready", showForm: true, canCancelForm: false });
    expect(profilesView(null, { formOpen: false, error: null }).state).toBe("loading");
    expect(profilesView(null, { formOpen: false, error: "lỗi" }).state).toBe("error");
  });

  it("lists profiles as cards and picks one", () => {
    const vm = profilesView(
      [kiet, { ...kiet, id: "p2", name: "Helen", kind: "child", cefr: null }],
      {
        formOpen: false,
        error: null,
      },
    );
    expect(vm.cards.map((c) => c.subtitle)).toEqual(["Người lớn · B1", "Trẻ em"]);
    const root = document.createElement("div");
    const onPick = vi.fn();
    const onOpenForm = vi.fn();
    renderProfiles(root, vm, {
      onPick,
      onOpenForm,
      onCreate: noop,
      onCancelForm: noop,
      onRetry: noop,
    });
    (root.querySelector('[data-profile="p2"]') as HTMLButtonElement).click();
    expect(onPick).toHaveBeenCalledWith("p2");
    (root.querySelector('[data-testid="add-profile"]') as HTMLButtonElement).click();
    expect(onOpenForm).toHaveBeenCalled();
    expect(root.querySelector("form")).toBeNull();
  });

  it("lets a learner say their level instead of the placement test", () => {
    const base = { name: "Như", kind: "child", occupation: "", interests: "", goal: "10" };
    const read = readProfileForm({ ...base, startCefr: "B1" });
    expect(read).toMatchObject({ ok: true, input: { startCefr: "B1" } });
    expect(read.ok && "fixedLevel" in read.input).toBe(false);
    const fixed = readProfileForm({ ...base, startCefr: "B2", fixedLevel: true });
    expect(fixed).toMatchObject({ ok: true, input: { startCefr: "B2", fixedLevel: true } });
    const none = readProfileForm({ ...base, startCefr: "" });
    expect(none.ok && "startCefr" in none.input).toBe(false); // the placement test decides
    const odd = readProfileForm({ ...base, startCefr: "Z9", fixedLevel: true });
    expect(odd.ok && "startCefr" in odd.input).toBe(false);
  });

  it("asks everyone their level; only an admin may fix it", () => {
    const draw = (isAdmin: boolean) => {
      setAccount({ email: "a@x.vn", local: false, logoutUrl: null, isAdmin });
      const root = document.createElement("div");
      const vm = profilesView([], { formOpen: true, error: null });
      renderProfiles(root, vm, {
        onPick: noop,
        onCreate: noop,
        onOpenForm: noop,
        onCancelForm: noop,
        onRetry: noop,
      });
      return root;
    };
    const learner = draw(false);
    const level = learner.querySelector('[data-testid="start-cefr"]') as HTMLSelectElement;
    expect(level.options[0]?.textContent).toBe("Chưa biết, làm bài xếp lớp");
    expect(level.options.length).toBe(6);
    expect(learner.querySelector('[data-testid="fixed-level"]')).toBeNull();
    const admin = draw(true);
    const fixed = admin.querySelector('[data-testid="fixed-level"]') as HTMLInputElement;
    expect(fixed.closest("label")?.hidden).toBe(true); // only once a level is chosen
    const adminLevel = admin.querySelector('[data-testid="start-cefr"]') as HTMLSelectElement;
    adminLevel.value = "B1";
    adminLevel.dispatchEvent(new Event("change"));
    expect(fixed.closest("label")?.hidden).toBe(false);
    setAccount(LOCAL_ME);
  });

  it("checks the form before sending it", () => {
    const base = { kind: "child", occupation: " lớp 3 ", interests: "", goal: "15" };
    expect(readProfileForm({ ...base, name: "  " })).toMatchObject({ ok: false });
    expect(readProfileForm({ ...base, name: "x".repeat(41) })).toMatchObject({ ok: false });
    expect(readProfileForm({ ...base, name: " Helen ", goal: "999" })).toEqual({
      ok: true,
      input: {
        name: "Helen",
        kind: "child",
        occupation: "lớp 3",
        interests: "",
        dailyGoalMin: 10,
        goalCefr: null,
        goalMonths: 4,
        commitDays: 5,
      },
    });
    // the commitment is 3 to 7 days a week
    const days = (commitDays: string) => {
      const read = readProfileForm({ ...base, name: "Helen", commitDays });
      return read.ok ? read.input.commitDays : null;
    };
    expect([days("3"), days("7"), days("1"), days("12"), days("x")]).toEqual([3, 7, 3, 7, 5]);
  });

  it("submits the form, shows problems and can be cancelled", () => {
    const root = document.createElement("div");
    const onCreate = vi.fn();
    const onCancelForm = vi.fn();
    const onRetry = vi.fn();
    const vm = profilesView([kiet], { formOpen: true, error: "Tên đã có" });
    renderProfiles(root, vm, { onPick: noop, onOpenForm: noop, onCreate, onCancelForm, onRetry });
    expect(root.textContent).toContain("Tên đã có");
    const form = root.querySelector("form") as HTMLFormElement;
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    expect(onCreate).not.toHaveBeenCalled();
    expect(root.querySelector(".form-error")?.textContent).toContain("nhập tên");
    (form.querySelector('[name="name"]') as HTMLInputElement).value = "Helen";
    (form.querySelector('[name="kind"]') as HTMLSelectElement).value = "child";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    expect(onCreate).toHaveBeenCalledWith(
      expect.objectContaining({ name: "Helen", kind: "child" }),
    );
    (root.querySelector(".form-actions .ghost") as HTMLButtonElement).click();
    expect(onCancelForm).toHaveBeenCalled();
    renderProfiles(root, profilesView(null, { formOpen: false, error: "Mất mạng" }), {
      onPick: noop,
      onOpenForm: noop,
      onCreate,
      onCancelForm,
      onRetry,
    });
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(onRetry).toHaveBeenCalled();
  });
});

describe("home", () => {
  const idea = {
    id: "m1",
    type: "listen_story",
    skillId: "",
    skillTitleVi: "",
    titleEn: "A trip",
    titleVi: "Chuyến đi",
    whyVi: "Luyện nghe",
    source: "roadmap",
    status: "suggested",
    kind: "standard",
    xp: 70,
    band: null,
    dueOn: "2026-12-02",
    slot: 1,
    targetSkill: "listening",
    tries: 0,
    canRetry: false,
  };
  const home: Home = {
    profile: kiet,
    recentLessons: [lesson("l1")],
    totalLessons: 4,
    suggestions: [idea],
    game: {
      level: 2,
      xp: 70,
      xpNeeded: 170,
      realm: "A2",
      floors: 10,
      bar: 700,
      barNeeded: 6600,
      full: false,
      streak: 3,
      bestStreak: 3,
      totalXp: 220,
    },
    triangle: null,
    competency: null,
    quest: null,
    exams: null,
    balance: null,
    course: null,
    activity: [],
    weekXp: 0,
    progress: [],
    ledger: [],
    ledgerMore: false,
    dayXp: 0,
    dayXpCap: 400,
    access: null,
    roadmap: null,
    goal: null,
  };

  it("greets by the time of day", () => {
    expect([6, 12, 15, 21].map(greetingFor)).toEqual([
      "Chào buổi sáng",
      "Chào buổi trưa",
      "Chào buổi chiều",
      "Chào buổi tối",
    ]);
  });

  it("welcomes a new learner and invites a returning one", () => {
    const fresh = homeView(
      {
        profile: kiet,
        recentLessons: [],
        totalLessons: 0,
        suggestions: [idea],
        game: null,
        triangle: null,
        competency: null,
        quest: null,
        exams: null,
        balance: null,
        course: null,
        activity: [],
        weekXp: 0,
        progress: [],
        ledger: [],
        ledgerMore: false,
        dayXp: 0,
        dayXpCap: 400,
        access: null,
        roadmap: null,
        goal: null,
      },
      NOW,
      null,
    );
    expect(fresh.today).toBeNull(); // the first lesson is for getting to know Emma
    expect(fresh.effort).toBeNull();
    expect(fresh.startLabel).toBe("Gặp Emma lần đầu");
    expect(fresh.emptyText).toContain("Chưa có buổi học");
    const vm = homeView(home, NOW, null);
    expect(vm.greeting).toBe("Chào buổi tối, Kiệt!");
    expect(vm.subtitle).toContain("4 buổi");
    expect(vm.canSeeAll).toBe(true);
    expect(vm.lessons[0]).toMatchObject({ durationText: "10 phút", turnsText: "12 lượt nói" });
    expect(vm.today?.cards).toEqual([
      {
        id: "m1",
        icon: "headphones",
        tone: "sky",
        kind: "Nghe kể chuyện",
        title: "Chuyến đi",
        why: "Luyện nghe",
        xpText: "+70 XP",
        state: "todo",
        stateText: "Chưa làm",
        canStart: true,
        startLabel: "Bắt đầu",
        canSkip: true,
      },
    ]);
    expect(vm.effort?.bar.title).toBe("Fledgling · Lv 2/10");
    expect(vm.startLabel).toBe("Nói tự do");
  });

  it("the main button follows what the learner may do live: enrol, place, chat, buy", () => {
    const freeTalk = {
      usedS: 0,
      leftS: 10800,
      allowanceS: 10800,
      dailyS: 10800,
      extraMin: 30,
      extraPrice: 15,
    };
    const on = {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
      onEnroll: vi.fn(),
      onPlacement: vi.fn(),
      onBuyFreeTalk: vi.fn(),
    };
    const press = (stage: "enroll" | "placement" | "open", leftS = 10800) => {
      const root = document.createElement("div");
      const access = { stage, freeTalk: { ...freeTalk, leftS } };
      renderHome(root, homeView({ ...home, access }, NOW, null), on);
      const start = root.querySelector('[data-testid="start-lesson"]') as HTMLButtonElement;
      start.click();
      return { root, label: start.textContent };
    };

    const enrol = press("enroll");
    expect(enrol.label).toBe("Đăng ký khoá học");
    expect(on.onEnroll).toHaveBeenCalledOnce();
    // nothing can start before a course: no missions offered
    expect(enrol.root.querySelector("[data-testid=topic-start]")).toBeNull();

    expect(press("placement").label).toBe("Làm bài xếp lớp");
    expect(on.onPlacement).toHaveBeenCalledOnce();

    const chat = press("open");
    expect(chat.label).toBe("Tán gẫu với Emma");
    expect(chat.root.textContent).toContain(
      "Còn 3 tiếng tán gẫu hôm nay, nói bao nhiêu lần cũng được.",
    );
    expect(press("open", 4500).root.textContent).toContain("Còn 1 tiếng 15 phút tán gẫu hôm nay");
    expect(press("open", 600).root.textContent).toContain("Còn 10 phút tán gẫu hôm nay");
    expect(chat.root.querySelector("[data-testid=topic-start]")).not.toBeNull();
    expect(on.onStart).toHaveBeenCalledTimes(3);

    const buy = press("open", 0);
    expect(buy.label).toBe("Tán gẫu thêm 30 phút · 15 credit");
    // it says why, and it is a small button: the day's free hours are used
    expect(buy.root.textContent).toContain("đã tán gẫu hết 3 tiếng miễn phí");
    expect(buy.root.querySelector("[data-testid=start-lesson]")?.className).toBe("ghost");
    expect(press("open", 30).label).toBe("Tán gẫu thêm 30 phút · 15 credit"); // < 1 minute left
    expect(on.onBuyFreeTalk).toHaveBeenCalledTimes(2);
  });

  it("starts a lesson, opens a past one, and reports trouble", () => {
    const root = document.createElement("div");
    const on = {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
    };
    renderHome(root, homeView(home, NOW, null), on);
    (root.querySelector("[data-testid=topic-start]") as HTMLButtonElement).click();
    (root.querySelector("[data-topic=m1] .ghost") as HTMLButtonElement).click();
    expect(on.onStartTopic).toHaveBeenCalledWith("m1");
    expect(on.onSkipTopic).toHaveBeenCalledWith("m1");
    (root.querySelector('[data-testid="start-lesson"]') as HTMLButtonElement).click();
    (root.querySelector('[data-lesson="l1"]') as HTMLButtonElement).click();
    (root.querySelector("section:last-child .ghost") as HTMLButtonElement).click();
    expect(on.onStart).toHaveBeenCalled();
    expect(on.onOpenLesson).toHaveBeenCalledWith("l1");
    expect(on.onSeeAll).toHaveBeenCalled();
    renderHome(root, homeView(null, NOW, null), on);
    expect(root.textContent).toContain("Đang tải");
    renderHome(root, homeView(null, NOW, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
  });
});

describe("history", () => {
  it("loads older lessons with Xem thêm", () => {
    const data = { items: [lesson("l3"), lesson("l2")], meta: { total: 45, page: 2, limit: 20 } };
    const vm = historyView(data, NOW, null);
    expect(vm).toMatchObject({ countText: "2/45 buổi", nextPage: 3 });
    const root = document.createElement("div");
    const on = { onOpenLesson: vi.fn(), onPage: vi.fn(), onRetry: vi.fn() };
    renderHistory(root, vm, on);
    const more = root.querySelector("[data-testid=load-more]") as HTMLButtonElement;
    more.click();
    expect(on.onPage.mock.calls).toEqual([[3]]);
    expect(more.disabled).toBe(true);
    const all = historyView({ ...data, meta: { total: 2, page: 1, limit: 20 } }, NOW, null);
    expect(all.nextPage).toBeNull();
    (root.querySelector('[data-lesson="l2"]') as HTMLButtonElement).click();
    expect(on.onOpenLesson).toHaveBeenCalledWith("l2");
  });

  it("handles the empty, loading and error states", () => {
    const empty = historyView({ items: [], meta: { total: 0, page: 1, limit: 20 } }, NOW, null);
    expect(empty).toMatchObject({ emptyText: "Chưa có buổi học nào.", countText: "" });
    const root = document.createElement("div");
    const on = { onOpenLesson: noop, onPage: noop, onRetry: vi.fn() };
    renderHistory(root, empty, on);
    expect(root.querySelector(".pager")).toBeNull();
    renderHistory(root, historyView(null, NOW, null), on);
    expect(root.textContent).toContain("Đang tải");
    renderHistory(root, historyView(null, NOW, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
  });
});

describe("lesson detail", () => {
  const detail: LessonDetail = {
    lesson: lesson("l1"),
    turns: [
      { seq: 1, who: "teacher", lang: "en", text: "Hi <b>Kiet</b>!", interrupted: false },
      { seq: 2, who: "learner", lang: "en", text: "I go market", interrupted: false },
    ],
    mistakes: [{ kind: "grammar", said: "I go", better: "I went", whyVi: "quá khứ" }],
    metrics: null,
    report: null,
    mission: null,
    xp: [],
    badges: [],
    evidence: [],
  };

  it("shows the summary, the corrections and the transcript as plain text", () => {
    const vm = lessonDetailView(
      { ...detail, lesson: { ...detail.lesson, status: "failed" } },
      NOW,
      null,
    );
    expect(vm.title).toBe("Buổi học Hôm nay 09:05");
    expect(vm.meta).toBe("10 phút · 12 lượt nói · Flyer · B1");
    const root = document.createElement("div");
    const on = {
      onBack: vi.fn(),
      onStart: vi.fn(),
      onRetry: vi.fn(),
      onRegrade: vi.fn(),
      onHome: vi.fn(),
    };
    renderLessonDetail(root, vm, on);
    expect(root.querySelector("b")).toBeNull(); // model text is never HTML
    expect(root.querySelectorAll(".caption")).toHaveLength(2);
    expect(root.textContent).toContain("I went");
    expect(root.textContent).toContain("You talked about AWS.");
    // the summary comes first, right under the lesson's numbers
    const summary = root.querySelector("[data-testid=lesson-summary]");
    expect(summary?.previousElementSibling?.textContent).toBe(vm.meta);
    (root.querySelector(".ghost") as HTMLButtonElement).click();
    (root.querySelector(".primary") as HTMLButtonElement).click();
    expect(on.onBack).toHaveBeenCalled();
    expect(on.onStart).toHaveBeenCalled();
  });

  it("tops the report with two sentences of the summary", () => {
    const graded = lesson("l1", {
      status: "evaluated",
      summaryVi: "Bạn nói tự tin. Bạn dùng thì quá khứ tốt! Lần sau luyện âm cuối.",
    });
    expect(shortSummary(graded)).toBe("Bạn nói tự tin. Bạn dùng thì quá khứ tốt!");
    expect(shortSummary(lesson("l1", { status: "recorded" }))).toBe(""); // the report says it
    expect(shortSummary(lesson("l1", { status: "failed" }))).toBe("You talked about AWS.");
    expect(shortSummary(lesson("l1", { status: "skipped", learnerTurns: 0, recap: "" }))).toBe("");
  });

  it("copes with an empty lesson, loading and errors", () => {
    const bare = {
      lesson: lesson("l1", { recap: "", cefr: null, learnerTurns: 0 }),
      turns: [],
      mistakes: [],
      metrics: null,
      report: null,
      mission: null,
      xp: [],
      badges: [],
      evidence: [],
    };
    const vm = lessonDetailView(bare, NOW, null);
    expect(vm.emptyText).toContain("chưa có lời thoại");
    const root = document.createElement("div");
    const on = { onBack: noop, onStart: noop, onRetry: vi.fn(), onRegrade: noop, onHome: noop };
    renderLessonDetail(root, vm, on);
    expect(root.querySelector("[data-testid=lesson-summary]")).toBeNull();
    renderLessonDetail(root, lessonDetailView(null, NOW, null), on);
    expect(root.textContent).toContain("Đang tải");
    renderLessonDetail(root, lessonDetailView(null, NOW, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
  });
});

describe("shell", () => {
  it("highlights the right link and swaps the page for the call screen", () => {
    expect([activeLink("home"), activeLink("lessonDetail"), activeLink("lesson")]).toEqual([
      "home",
      "history",
      null,
    ]);
    const call = el("main", { class: "app" });
    const ui = buildShell(call);
    const base = {
      profileName: "Kiệt",
      profileInitial: "K",
      profileHue: 120,
      lessonActive: false,
      xp: {
        levelText: "Fledgling · Lv 2/10",
        chipText: "Lv 2",
        stage: "A2",
        title: "Fledgling · Lv 2/10",
        xpText: "10/170 XP",
        percent: 6,
        streakText: "",
        streakDays: "0",
      },
    };
    renderShell(ui, { ...base, route: "home" });
    expect(call.hidden).toBe(true);
    expect(ui.page.hidden).toBe(false);
    expect(ui.links.home.classList.contains("active")).toBe(true);
    expect(ui.links.home.getAttribute("aria-current")).toBe("page");
    expect(ui.profileName.textContent).toBe("Kiệt");
    expect(ui.railXp.querySelector('[aria-label="Fledgling · Lv 2/10"]')?.textContent).toBe("Lv 2");
    renderShell(ui, { ...base, route: "lesson", lessonActive: true });
    expect(call.hidden).toBe(false);
    expect(ui.page.hidden).toBe(true);
    expect(ui.profileButton.disabled).toBe(true);
    const click = new MouseEvent("click", { cancelable: true });
    ui.links.history.dispatchEvent(click);
    expect(click.defaultPrevented).toBe(true); // no leaving mid-lesson
    renderShell(ui, { ...base, route: "profiles", profileName: null });
    expect(ui.profileButton.hidden).toBe(true);
    expect(ui.root.dataset.route).toBe("profiles");
  });
});
