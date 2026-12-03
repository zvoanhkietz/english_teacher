import { describe, expect, it, vi } from "vitest";
import { ApiError } from "../../src/api/client";
import type {
  Home,
  Lesson,
  LessonDetail,
  Mission,
  Profile,
  ProfileInput,
  Roadmap,
} from "../../src/api/schemas";
import { Coach, type CoachApi, type CoachDeps, READ_ONLY_NOTE } from "../../src/coach";
import { el } from "../../src/ui/dom";
import { buildShell } from "../../src/ui/shell";

const kiet: Profile = {
  id: "p1",
  name: "Kiet",
  kind: "adult",
  occupation: "",
  interests: "",
  dailyGoalMin: 10,
  cefr: null,
  createdAt: "2026-12-01T00:00:00+00:00",
  keepAudio: false,
  goalCefr: null,
  goalMonths: 4,
  commitDays: 5,
};
const lesson: Lesson = {
  id: "l1",
  profileId: "p1",
  startedAt: "2026-12-01T10:00:00+00:00",
  endedAt: null,
  durationS: 300,
  status: "recorded",
  learnerTurns: 5,
  learnerSeconds: 90,
  recap: "Nice talk.",
  cefr: null,
  overall: null,
  speaking: null,
  listening: null,
  summaryVi: null,
  focusVi: [],
  parts: {},
};
const idea: Mission = {
  id: "m1",
  type: "role_play",
  skillId: "a1.speak.shop",
  skillTitleVi: "Mua đồ đơn giản",
  titleEn: "At the market",
  titleVi: "Đi chợ mua đồ",
  whyVi: "Luyện hỏi giá",
  source: "starter",
  status: "suggested",
  kind: "long",
  xp: 100,
  band: null,
  dueOn: "2026-12-01",
  slot: 1,
  targetSkill: "",
  tries: 0,
  canRetry: false,
};
const game = {
  level: 3,
  xp: 40,
  xpNeeded: 180,
  realm: "A2",
  floors: 10,
  bar: 700,
  barNeeded: 6600,
  full: false,
  streak: 2,
  bestStreak: 4,
  totalXp: 360,
};
const quest = {
  days: [2, 5] as [number, number],
  missions: [3, 10] as [number, number],
  minutes: [9, 20] as [number, number],
  done: false,
  reward: 200,
  commitDays: 5,
};
const home: Home = {
  profile: kiet,
  recentLessons: [lesson],
  totalLessons: 1,
  suggestions: [idea],
  game,
  triangle: null,
  competency: null,
  quest,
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
  roadmap: null,
  goal: null,
};
const detail: LessonDetail = {
  lesson,
  turns: [],
  mistakes: [],
  metrics: null,
  report: null,
  mission: null,
  xp: [],
  badges: [],
  evidence: [],
};
const roadmap: Roadmap = {
  current: "A1",
  levels: [
    {
      level: "A1",
      state: "open",
      mastered: 0,
      skills: [
        {
          id: "a1.speak.daily",
          missionTypes: ["free_talk"],
          strand: "speak",
          titleVi: "Kể một ngày của mình",
          canDoEn: "can describe their day",
          mastery: 40,
          ratings: 1,
          mastered: false,
        },
      ],
    },
  ],
};
const flush = async () => {
  for (let i = 0; i < 5; i++) await Promise.resolve();
};

interface SetupOptions {
  saved?: string | null;
  hash?: string;
  api?: Partial<CoachApi>;
  later?: (run: () => void, ms: number) => void;
  saveFile?: (name: string, text: string) => void;
  looks?: CoachDeps["looks"];
}

function setup(opts: SetupOptions = {}) {
  const shell = buildShell(el("main", { class: "app" }));
  let hash = opts.hash ?? "";
  let saved = opts.saved ?? null;
  let active = false;
  const api: CoachApi = {
    listProfiles: vi.fn(async () => [kiet]),
    createProfile: vi.fn(async (input) => ({ ...kiet, id: "p9", name: input.name })),
    home: vi.fn(async () => home),
    lessons: vi.fn(async (_id, page) => ({
      items: [lesson],
      meta: { total: 45, page, limit: 20 },
    })),
    lesson: vi.fn(async () => detail),
    evaluate: vi.fn(async () => detail),
    trend: vi.fn(async () => []),
    roadmap: vi.fn(async () => roadmap),
    practice: vi.fn(async () => ({ ...idea, id: "m9", titleVi: "Kể một ngày của mình" })),
    skipMission: vi.fn(async () => undefined),
    restoreMission: vi.fn(async () => undefined),
    notebook: vi.fn(async () => ({
      mistakes: [],
      words: [{ en: "pillow", vi: "cái gối", count: 1 }],
    })),
    review: vi.fn(async () => ({ ...idea, id: "m7", type: "vocab_guess", titleVi: "Ôn từ mới" })),
    game: vi.fn(async () => ({ summary: game, badges: [], ledger: [], quest })),
    checkin: vi.fn(async () => ({ changes: [], game, declining: [] })),
    openExam: vi.fn(async () => ({ ...idea, id: "x1", kind: "placement", source: "exam" })),
    updateProfile: vi.fn(async (_id: string, patch: Partial<ProfileInput>) => ({
      ...kiet,
      ...patch,
    })),
    deleteProfile: vi.fn(async () => undefined),
    exportProfile: vi.fn(async () => '{"version":1}'),
    rules: vi.fn(async (_id: string, type: string) => ({
      type,
      scored: false,
      exam: false,
      howTo: ["Trò chuyện tự nhiên."],
      xp: [
        { text: "Hoàn thành buổi", delta: "+20" },
        { text: "Bỏ dở buổi", delta: "−10" },
      ],
      note: "XP không xuống dưới 0.",
    })),
    ...opts.api,
  };
  const lessonPort = {
    setProfile: vi.fn(),
    start: vi.fn(),
    setVisible: vi.fn(),
    isActive: () => active,
  };
  const session = {
    load: () => saved,
    save: vi.fn((id: string | null) => {
      saved = id;
    }),
  };
  const coach = new Coach({
    shell,
    api,
    lesson: lessonPort,
    nav: {
      get: () => hash,
      set: (h) => {
        hash = h;
      },
    },
    session,
    now: () => new Date(2026, 11, 2, 20, 0),
    later: opts.later ?? (() => undefined),
    saveFile: opts.saveFile ?? (() => undefined),
    ...(opts.looks ? { looks: opts.looks } : {}),
  });
  const page = shell.page;
  return {
    coach,
    shell,
    page,
    api,
    lessonPort,
    session,
    hash: () => hash,
    go: (h: string) => {
      hash = h;
      coach.onHashChange();
    },
    setActive: (on: boolean) => {
      active = on;
      coach.lessonActiveChanged();
    },
    click: (selector: string) => (page.querySelector(selector) as HTMLElement).click(),
  };
}

describe("Coach", () => {
  it("asks who is learning first, then goes home with the chosen profile", async () => {
    const t = setup();
    t.coach.start();
    expect(t.hash()).toBe("#/profiles");
    expect(t.page.textContent).toContain("Đang tải");
    await flush();
    t.click('[data-profile="p1"]');
    expect(t.session.save).toHaveBeenCalledWith("p1");
    expect(t.lessonPort.setProfile).toHaveBeenLastCalledWith("p1");
    expect(t.hash()).toBe("#/home");
    await flush();
    expect(t.page.textContent).toContain("Kiet");
    expect(t.shell.profileName.textContent).toBe("Kiet");
  });

  it("creates the first profile from the form", async () => {
    const t = setup({ api: { listProfiles: vi.fn(async () => []) } });
    t.coach.start();
    await flush();
    const form = t.page.querySelector("form") as HTMLFormElement;
    (form.querySelector('[name="name"]') as HTMLInputElement).value = "Helen";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await flush();
    expect(t.api.createProfile).toHaveBeenCalledWith(expect.objectContaining({ name: "Helen" }));
    expect(t.session.save).toHaveBeenCalledWith("p9");
    expect(t.hash()).toBe("#/home");
  });

  it("keeps the form open with the server's message when creating fails", async () => {
    const createProfile = vi.fn(async () => {
      throw new ApiError("validation_failed", "Dữ liệu chưa hợp lệ", 422);
    });
    const t = setup({ api: { createProfile } });
    t.coach.start();
    await flush();
    t.click('[data-testid="add-profile"]');
    const form = t.page.querySelector("form") as HTMLFormElement;
    (form.querySelector('[name="name"]') as HTMLInputElement).value = "Helen";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await flush();
    expect(t.page.textContent).toContain("Dữ liệu chưa hợp lệ");
    expect(t.page.querySelector("form")).not.toBeNull();
    t.click(".form-actions .ghost"); // cancel goes back to the cards
    expect(t.page.querySelector("form")).toBeNull();
  });

  it("starts a lesson from home and shows the saved lesson afterwards", async () => {
    const t = setup({ saved: "p1" });
    t.coach.start();
    await flush();
    t.click('[data-testid="start-lesson"]');
    await flush();
    expect(t.api.rules).toHaveBeenCalledWith("p1", "free"); // free talk shows its rules too
    (t.shell.root.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(t.hash()).toBe("#/lesson");
    expect(t.lessonPort.start).toHaveBeenCalledOnce();
    expect(t.lessonPort.setVisible).toHaveBeenLastCalledWith(true);
    expect(t.shell.call.hidden).toBe(false);
    t.setActive(true);
    t.go("#/history"); // the back button mid-lesson
    expect(t.hash()).toBe("#/lesson");
    t.setActive(false);
    t.coach.lessonSaved("l1");
    expect(t.hash()).toBe("#/history/l1");
    await flush();
    expect(t.api.lesson).toHaveBeenCalledWith("l1");
    expect(t.page.textContent).toContain("Nice talk.");
    t.click(".lesson-detail .primary"); // "Học tiếp"
    await flush();
    (t.shell.root.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(t.lessonPort.start).toHaveBeenCalledTimes(2);
  });

  it("browses history pages and opens a lesson", async () => {
    const t = setup({ saved: "p1", hash: "#/history" });
    t.coach.start();
    await flush();
    expect(t.api.lessons).toHaveBeenCalledWith("p1", 1, 20);
    (t.page.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    await flush();
    expect(t.api.lessons).toHaveBeenLastCalledWith("p1", 2, 20);
    t.click('[data-lesson="l1"]');
    expect(t.hash()).toBe("#/history/l1");
    await flush();
    t.click(".lesson-detail .ghost"); // back
    expect(t.hash()).toBe("#/history");
  });

  it("forgets a profile that no longer exists", async () => {
    const gone = vi.fn(async () => {
      throw new ApiError("not_found", "Không tìm thấy", 404);
    });
    const t = setup({ saved: "p1", api: { home: gone } });
    t.coach.start();
    await flush();
    expect(t.session.save).toHaveBeenCalledWith(null);
    expect(t.lessonPort.setProfile).toHaveBeenLastCalledWith(null);
    expect(t.hash()).toBe("#/profiles");
  });

  it("shows a retry when loading fails and ignores answers that arrive too late", async () => {
    let fail = true;
    const flaky = vi.fn(async () => {
      if (fail) throw new Error("offline");
      return home;
    });
    const t = setup({ saved: "p1", api: { home: flaky } });
    t.coach.start();
    await flush();
    expect(t.page.textContent).toContain("Không tải được dữ liệu");
    fail = false;
    t.click(".error-box button");
    await flush();
    expect(t.page.textContent).toContain("Kiet");

    let release: (h: Home) => void = () => undefined;
    const slow = vi.fn(
      () =>
        new Promise<Home>((resolve) => {
          release = resolve;
        }),
    );
    const late = setup({ saved: "p1", api: { home: slow } });
    late.coach.start();
    late.go("#/history");
    await flush();
    release(home); // the home answer arrives after the learner moved on
    await flush();
    expect(late.page.querySelector('[data-testid="history"]')).not.toBeNull();
  });

  it("shows the page asked for last when two history pages are requested quickly", async () => {
    const waiting: ((value: {
      items: Lesson[];
      meta: { total: number; page: number; limit: number };
    }) => void)[] = [];
    const lessons = vi.fn(
      (_id: string, _page: number) =>
        new Promise<{ items: Lesson[]; meta: { total: number; page: number; limit: number } }>(
          (resolve) => {
            waiting.push(resolve);
          },
        ),
    );
    const t = setup({ saved: "p1", hash: "#/history", api: { lessons } });
    t.coach.start();
    waiting[0]?.({ items: [lesson], meta: { total: 60, page: 1, limit: 20 } });
    await flush();
    const next = () =>
      (t.page.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    next(); // page 2 requested...
    const second = waiting[1];
    await flush();
    t.go("#/home");
    t.go("#/history"); // ...then the list is asked for again (page 1)
    waiting[2]?.({ items: [lesson], meta: { total: 60, page: 1, limit: 20 } });
    await flush();
    second?.({ items: [], meta: { total: 60, page: 2, limit: 20 } }); // the old answer arrives late
    await flush();
    expect(t.page.textContent).toContain("1/60 buổi");
  });

  it("the XP history on home brings older lines with Xem thêm, keeping the ones shown", async () => {
    const entry = (n: number) => ({
      lessonId: null,
      reason: "mission_done",
      detail: "",
      delta: n,
      applied: n,
      levelAfter: 1,
      xpAfter: n,
      at: "2026-12-01T03:00:00+00:00",
    });
    const five = [1, 2, 3, 4, 5].map(entry);
    const older = Array.from({ length: 20 }, (_, i) => entry(100 + i));
    const game = vi
      .fn()
      .mockResolvedValueOnce({ summary: home.game, badges: [], ledger: older, quest: null })
      .mockResolvedValueOnce({ summary: home.game, badges: [], ledger: [entry(900)], quest: null });
    const withBook = { ...home, totalLessons: 4, ledger: five, ledgerMore: true };
    const t = setup({ saved: "p1", api: { home: vi.fn(async () => withBook), game } });
    t.coach.start();
    await flush();
    const rows = () => t.page.querySelectorAll("[data-testid=xp-history] tbody tr").length;
    expect(rows()).toBe(5);
    t.click("[data-testid=xp-book] [data-testid=load-more]");
    // the page stays as it is while the older lines are fetched: drawn as "loading" it
    // collapsed and the learner landed back at the top of the home page
    for (let tick = 0; tick < 3; tick += 1) {
      await Promise.resolve();
      expect(rows()).toBeGreaterThanOrEqual(5);
      expect(t.page.textContent).not.toContain("Đang tải");
    }
    await flush();
    expect(game).toHaveBeenLastCalledWith("p1", 20, 5); // after the five that are shown
    expect(rows()).toBe(25);
    t.click("[data-testid=xp-book] [data-testid=load-more]"); // a full page: more may wait
    await flush();
    expect(game).toHaveBeenLastCalledWith("p1", 20, 25);
    expect(rows()).toBe(26);
    expect(t.page.querySelector("[data-testid=xp-book] [data-testid=load-more]")).toBeNull();
  });

  it("switches profile from the rail and sees all lessons from home", async () => {
    const many = { ...home, totalLessons: 9 };
    const t = setup({ saved: "p1", api: { home: vi.fn(async () => many) } });
    t.coach.start();
    await flush();
    t.click("section:last-child .ghost"); // "Xem tất cả"
    expect(t.hash()).toBe("#/history");
    await flush();
    t.click('[data-lesson="l1"]');
    await flush();
    t.go("#/profiles"); // "Đổi hồ sơ" in the account menu
    expect(t.hash()).toBe("#/profiles");
    await flush();
    expect(t.page.querySelector('[data-profile="p1"]')).not.toBeNull();
  });

  it("keeps checking a lesson that is being graded, and stops when the learner leaves", async () => {
    const timers: (() => void)[] = [];
    const lessonApi = vi.fn(async () => detail);
    const t = setup({
      saved: "p1",
      hash: "#/history/l1",
      api: { lesson: lessonApi },
      later: (run) => timers.push(run),
    });
    t.coach.start();
    await flush();
    expect(timers).toHaveLength(1);
    const shown = t.page.firstElementChild;
    timers.shift()?.();
    expect(t.page.textContent).not.toContain("Đang tải"); // checking again does not blank it
    await flush();
    expect(lessonApi).toHaveBeenCalledTimes(2);
    expect(shown).not.toBeNull();
    t.go("#/home");
    await flush();
    timers.shift()?.(); // fires after leaving: nothing happens
    await flush();
    expect(lessonApi).toHaveBeenCalledTimes(2);
  });

  it("reloads the open report when grading finishes, and regrades on request", async () => {
    const graded = { ...detail, lesson: { ...lesson, status: "failed" as const, overall: 60 } };
    const lessonApi = vi.fn(async () => graded);
    const evaluate = vi.fn(async () => ({
      ...graded,
      lesson: { ...graded.lesson, status: "evaluated" as const },
    }));
    const t = setup({ saved: "p1", hash: "#/history/l1", api: { lesson: lessonApi, evaluate } });
    t.coach.start();
    await flush();
    t.coach.reportReady("other");
    t.coach.reportReady("l1");
    await flush();
    expect(lessonApi).toHaveBeenCalledTimes(2);
    (t.page.querySelector("[data-testid=regrade]") as HTMLButtonElement).click();
    await flush();
    expect(evaluate).toHaveBeenCalledWith("l1");
    expect(t.page.querySelector("[data-testid=regrade]")).toBeNull();
  });

  it("history asks for the trend on the first page only", async () => {
    const trend = vi.fn(async () => []);
    const t = setup({ saved: "p1", hash: "#/history", api: { trend } });
    t.coach.start();
    await flush();
    expect(trend).toHaveBeenCalledOnce();
    t.coach.reportReady("l1"); // on the history page: reload it
    await flush();
    expect(trend).toHaveBeenCalledTimes(2);
  });

  it("starts a lesson from a topic card with its mission, and skips topics", async () => {
    const t = setup({ saved: "p1", hash: "#/home" });
    t.coach.start();
    await flush();
    // the first lesson of the profile is not a topic lesson; this one has had one
    const card = t.page.querySelector("[data-topic=m1]") as HTMLElement;
    (card.querySelector("[data-testid=topic-start]") as HTMLButtonElement).click();
    await flush();
    // the rules come first; nothing starts until "Bắt đầu"
    const sheet = t.shell.root.querySelector("[data-testid=challenge-sheet]");
    expect(sheet?.textContent).toContain("Hoàn thành buổi");
    expect(sheet?.textContent).toContain("+100 XP khi đạt"); // what this mission pays
    expect(t.api.rules).toHaveBeenCalledWith("p1", "role_play");
    expect(t.lessonPort.start).not.toHaveBeenCalled();
    (t.shell.root.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")).toBeNull();
    expect(t.lessonPort.start).toHaveBeenCalledWith({
      id: "m1",
      type: "role_play",
      titleVi: "Đi chợ mua đồ",
      goalVi: "Mục tiêu: Mua đồ đơn giản",
    });
    expect(t.hash()).toBe("#/lesson");
    t.go("#/home");
    await flush();
    (t.page.querySelector("[data-topic=m1] .ghost") as HTMLButtonElement).click();
    await flush();
    expect(t.api.skipMission).toHaveBeenCalledWith("p1", "m1");
    expect(t.api.home).toHaveBeenCalledTimes(3);
  });

  it("the roadmap shows skills, their details, and practises one", async () => {
    const t = setup({ saved: "p1", hash: "#/roadmap" });
    t.coach.start();
    await flush();
    expect(t.shell.links.roadmap.classList.contains("active")).toBe(true);
    (t.page.querySelector("[data-skill='a1.speak.daily']") as HTMLButtonElement).click();
    expect(t.page.querySelector("[data-testid=skill-detail]")?.textContent).toContain(
      "Thành thạo 40% sau 1 lần chấm",
    );
    (t.page.querySelector("[data-testid=practice-skill]") as HTMLButtonElement).click();
    await flush();
    expect(t.api.practice).toHaveBeenCalledWith("p1", "a1.speak.daily", "free_talk");
    (t.shell.root.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(t.lessonPort.start).toHaveBeenCalledWith(
      expect.objectContaining({ id: "m9", titleVi: "Kể một ngày của mình" }),
    );
  });

  it("a failed practice request shows the error on the roadmap", async () => {
    const practice = vi.fn(async () => {
      throw new ApiError("not_found", "Không thấy kỹ năng", 404);
    });
    const t = setup({ saved: "p1", hash: "#/roadmap", api: { practice } });
    t.coach.start();
    await flush();
    (t.page.querySelector("[data-skill='a1.speak.daily']") as HTMLButtonElement).click();
    (t.page.querySelector("[data-testid=practice-skill]") as HTMLButtonElement).click();
    await flush();
    expect(t.page.textContent).toContain("Không thấy kỹ năng");
    expect(t.lessonPort.start).not.toHaveBeenCalled();
  });

  it("opening the app closes a short week once and says so", async () => {
    const timers: (() => void)[] = [];
    const lost = {
      lessonId: null,
      reason: "missed_days",
      detail: "2",
      delta: -80,
      applied: -15,
      levelAfter: 3,
      xpAfter: 25,
      at: "",
    };
    const quest = { ...lost, reason: "weekly_missed", detail: "", delta: -100, applied: -10 };
    const checkin = vi.fn(async () => ({ changes: [lost, quest], game, declining: [] }));
    const t = setup({
      saved: "p1",
      hash: "#/home",
      api: { checkin },
      later: (run) => timers.push(run),
    });
    t.coach.start();
    await flush();
    expect(t.shell.toast.hidden).toBe(false);
    expect(t.shell.toast.textContent).toContain(
      "Tuần trước bạn học thiếu 2 ngày so với cam kết: −25 XP",
    );
    expect(t.shell.railXp.querySelector('[aria-label="Fledgling · Lv 3/10"]')).not.toBeNull();
    for (const run of timers) run();
    expect(t.shell.toast.hidden).toBe(true);
    t.go("#/history");
    t.go("#/home");
    await flush();
    expect(checkin).toHaveBeenCalledOnce();
  });

  it("the badges page shows the XP bar, the badges and the ledger", async () => {
    const t = setup({ saved: "p1", hash: "#/badges" });
    t.coach.start();
    await flush();
    expect(t.shell.links.badges.classList.contains("active")).toBe(true);
    expect(t.page.querySelector("[data-testid=badges-page]")?.textContent).toContain(
      "Fledgling · Lv 3/10",
    );
    expect(t.page.textContent).toContain("Chưa có điểm nào");
  });

  it("settings save the profile, export the data and delete only after the name is typed", async () => {
    const saved: [string, string][] = [];
    const t = setup({
      saved: "p1",
      hash: "#/settings",
      saveFile: (name, text) => saved.push([name, text]),
    });
    t.coach.start();
    await flush();
    const form = t.page.querySelector("[data-testid=settings-form]") as HTMLFormElement;
    (form.querySelector("input[name=name]") as HTMLInputElement).value = "Kiệt Võ";
    (form.querySelector("input[name=keepAudio]") as HTMLInputElement).checked = true;
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    await flush();
    expect(t.api.updateProfile).toHaveBeenCalledWith(
      "p1",
      expect.objectContaining({ name: "Kiệt Võ", keepAudio: true }),
    );
    expect(t.page.textContent).toContain("Đã lưu thay đổi.");
    (t.page.querySelector("[data-testid=export]") as HTMLButtonElement).click();
    await flush();
    expect(saved).toEqual([["emma-p1-20261202.json", '{"version":1}']]);
    const remove = t.page.querySelector("[data-testid=delete-profile]") as HTMLButtonElement;
    const confirm = t.page.querySelector("[data-testid=delete-confirm]") as HTMLInputElement;
    expect(remove.disabled).toBe(true);
    confirm.value = " kiet ";
    confirm.dispatchEvent(new Event("input"));
    expect(remove.disabled).toBe(false);
    remove.click();
    await flush();
    expect(t.api.deleteProfile).toHaveBeenCalledWith("p1");
    expect(t.hash()).toBe("#/profiles");
    expect(t.session.save).toHaveBeenLastCalledWith(null);
  });

  it("a failed save or export keeps the form and says why", async () => {
    const boom = async () => {
      throw new ApiError("validation_failed", "Dữ liệu nhập chưa hợp lệ.", 422);
    };
    const t = setup({
      saved: "p1",
      hash: "#/settings",
      api: { updateProfile: boom, exportProfile: boom },
    });
    t.coach.start();
    await flush();
    (t.page.querySelector("[data-testid=export]") as HTMLButtonElement).click();
    await flush();
    expect(t.page.textContent).toContain("Dữ liệu nhập chưa hợp lệ.");
    expect(t.page.querySelector("[data-testid=settings-form]")).not.toBeNull();
  });

  it("'Để sau' closes the rules without starting, and missing rules never block a start", async () => {
    const t = setup({ saved: "p1", hash: "#/home" });
    t.coach.start();
    await flush();
    (t.page.querySelector("[data-testid=topic-start]") as HTMLButtonElement).click();
    await flush();
    const later = [
      ...t.shell.root.querySelectorAll(".challenge-sheet .ghost"),
    ][0] as HTMLButtonElement;
    later.click();
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")).toBeNull();
    expect(t.lessonPort.start).not.toHaveBeenCalled();
    const broken = setup({
      saved: "p1",
      hash: "#/home",
      api: {
        rules: vi.fn(async () => {
          throw new Error("down");
        }),
      },
    });
    broken.coach.start();
    await flush();
    (broken.page.querySelector("[data-testid=topic-start]") as HTMLButtonElement).click();
    await flush();
    expect(broken.lessonPort.start).toHaveBeenCalled();
  });

  it("the round Học button and the call's Trang chủ button work from anywhere", async () => {
    const t = setup({ saved: "p1", hash: "#/history" });
    t.coach.start();
    await flush();
    t.shell.learnButton.click();
    await flush();
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")?.textContent).toContain(
      "Nói tự do",
    );
    t.coach.goHome();
    expect(t.hash()).toBe("#/home");
  });

  it("the notebook turns its words into a review lesson, and a skipped topic can be undone", async () => {
    const t = setup({ saved: "p1", hash: "#/notebook" });
    t.coach.start();
    await flush();
    expect(t.shell.links.notebook.classList.contains("active")).toBe(true);
    (t.page.querySelector("[data-testid=review-words]") as HTMLButtonElement).click();
    await flush();
    expect(t.api.review).toHaveBeenCalledWith("p1", "words");
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")?.textContent).toContain(
      "Ôn từ mới",
    );
    (t.shell.root.querySelector(".challenge-sheet .ghost") as HTMLButtonElement).click();
    t.go("#/home");
    await flush();
    (t.page.querySelector("[data-topic=m1] .topic-skip") as HTMLButtonElement).click();
    await flush();
    const undo = t.shell.toast.querySelector(".toast-action") as HTMLButtonElement;
    expect(t.shell.toast.textContent).toContain("Đã bỏ qua nhiệm vụ.");
    undo.click();
    await flush();
    expect(t.api.restoreMission).toHaveBeenCalledWith("p1", "m1");
  });

  it("settings can change Emma's character and room", async () => {
    const set = vi.fn();
    const looks = {
      get: () => ({
        avatar: "mao",
        background: "classroom",
        avatars: [
          { id: "mao", label: "Mao" },
          { id: "haru", label: "Haru" },
        ],
        backgrounds: [
          { id: "classroom", label: "Lớp học" },
          { id: "cafe", label: "Quán cà phê" },
        ],
      }),
      set,
    };
    const t = setup({ saved: "p1", hash: "#/settings", looks });
    t.coach.start();
    await flush();
    const room = t.page.querySelector("[data-testid=look-background]") as HTMLSelectElement;
    room.value = "cafe";
    room.dispatchEvent(new Event("change"));
    expect(set).toHaveBeenCalledWith("background", "cafe");
  });

  it("opens the placement test: its own rules first, then a lesson under exam conditions", async () => {
    const placement = {
      ...idea,
      id: "x0",
      type: "free_talk",
      titleVi: "Bài xếp lớp",
      whyVi: "Để biết bạn đang ở bậc nào",
      kind: "placement",
      source: "exam",
      xp: 100,
    };
    const rules = vi.fn(async (_id: string, type: string) => ({
      type,
      scored: false,
      exam: true,
      howTo: ["Bốn phần.", "Để hoàn thành: nói ít nhất 8 lượt."],
      xp: [{ text: "Hoàn thành bài xếp lớp (một lần)", delta: "+100" }],
      note: "",
    }));
    const t = setup({
      saved: "p1",
      hash: "#/home",
      api: {
        home: vi.fn(async () => ({ ...home, exams: { placement: true, breakthrough: null } })),
        openExam: vi.fn(async () => placement),
        rules,
      },
    });
    t.coach.start();
    await flush();
    t.click("[data-testid=placement-start]");
    await flush();
    expect(t.api.openExam).toHaveBeenCalledWith("p1", "placement");
    expect(rules).toHaveBeenCalledWith("p1", "free_talk", "x0"); // the rules of this very mission
    const sheet = t.shell.root.querySelector("[data-testid=challenge-sheet]") as HTMLElement;
    expect(sheet.dataset.exam).toBe("true");
    expect(sheet.textContent).toContain("+100 XP khi hoàn thành");
    expect(t.lessonPort.start).not.toHaveBeenCalled();
    (t.shell.root.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(t.lessonPort.start).toHaveBeenCalledWith({
      id: "x0",
      type: "free_talk",
      titleVi: "Bài xếp lớp",
      goalVi: "Bài kiểm tra: khung chat đóng, không có gợi ý",
      exam: true,
    });
    expect(t.hash()).toBe("#/lesson");
  });

  it("opens the breakthrough, and says so kindly when it is not open any more", async () => {
    const ability = { skill: "grammar", points: 199, band: "A2", measured: true, atGate: true };
    const ready = { skill: "grammar", points: 199, needed: 170, measured: true, ready: true };
    const withGate = {
      ...home,
      competency: {
        skills: [{ ...ability, declining: false, lost: 0, lastEvidenceOn: null }],
        overall: 199,
        band: "A2",
      },
      exams: {
        placement: false,
        breakthrough: {
          toBand: "B1",
          open: true,
          xpFull: true,
          skillsReady: true,
          skills: [ready],
          retryOn: null,
        },
      },
    };
    const homeCalls = vi.fn(async () => withGate);
    const openExam = vi
      .fn<CoachApi["openExam"]>()
      .mockResolvedValueOnce({
        ...idea,
        id: "x2",
        type: "free_talk",
        kind: "breakthrough",
        xp: 400,
      })
      .mockRejectedValueOnce(new ApiError("validation_failed", "Không hợp lệ", 422))
      .mockRejectedValueOnce(new ApiError("storage", "Máy chủ đang bận.", 500));
    const t = setup({ saved: "p1", hash: "#/home", api: { home: homeCalls, openExam } });
    t.coach.start();
    await flush();
    t.click("[data-testid=breakthrough-start]");
    await flush();
    expect(openExam).toHaveBeenCalledWith("p1", "breakthrough");
    expect(t.api.rules).toHaveBeenCalledWith("p1", "free_talk", "x2");
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")?.textContent).toContain(
      "+400 XP khi đạt",
    );
    (t.shell.root.querySelector(".challenge-sheet .ghost") as HTMLButtonElement).click();
    const loads = homeCalls.mock.calls.length;
    t.click("[data-testid=breakthrough-start]"); // taken in another tab meanwhile: 422
    await flush();
    expect(t.shell.toast.hidden).toBe(false);
    expect(t.shell.toast.textContent).toContain("Bài kiểm tra này chưa mở");
    expect(homeCalls.mock.calls.length).toBe(loads + 1); // the page shows what is true now
    expect(t.shell.root.querySelector("[data-testid=challenge-sheet]")).toBeNull();
    t.click("[data-testid=breakthrough-start]"); // another failure keeps the server's own words
    await flush();
    expect(t.shell.toast.textContent).toBe("Máy chủ đang bận.");
    expect(t.lessonPort.start).not.toHaveBeenCalled();
  });

  it("on opening the app, says which skills are sinking", async () => {
    const sinking = {
      skill: "listening",
      points: 238,
      band: "B1",
      measured: true,
      declining: true,
      atGate: false,
      lost: 12,
      lastEvidenceOn: "2026-10-20",
    };
    const checkin = vi.fn(async () => ({ changes: [], game, declining: [sinking] }));
    const t = setup({ saved: "p1", hash: "#/home", api: { checkin } });
    t.coach.start();
    await flush();
    expect(t.shell.toast.hidden).toBe(false);
    expect(t.shell.toast.textContent).toBe(
      "Kỹ năng Nghe (−12 điểm) đang giảm vì lâu chưa luyện. Làm nhiệm vụ ôn trong “Hôm nay” để giữ lại nhé.",
    );
  });
});

describe("support view: an admin looks at a learner's profile", () => {
  const learnerHome = { ...home, profile: { ...home.profile, id: "p7", name: "Trung" } };

  it("shows the learner's pages under a strip, saves nothing, and goes back on Thoát", async () => {
    const homeOf = vi.fn(async (id: string) => (id === "p7" ? learnerHome : home));
    const t = setup({ saved: "p1", api: { home: homeOf } });
    t.coach.start();
    await flush();
    const checkins = (t.api.checkin as ReturnType<typeof vi.fn>).mock.calls.length;
    t.go("#/admin");
    t.coach.viewProfile("p7", "Trung");
    await flush();
    expect(t.hash()).toBe("#/home");
    expect(homeOf).toHaveBeenLastCalledWith("p7");
    expect(t.shell.supportBar.hidden).toBe(false);
    expect(t.shell.supportText.textContent).toBe("Đang xem hồ sơ của Trung để hỗ trợ · chỉ xem");
    expect(t.shell.root.dataset.support).toBe("on");
    // nothing in this browser now points at the learner, and no missed days are charged
    expect(t.session.save).not.toHaveBeenCalledWith("p7");
    expect(t.lessonPort.setProfile).not.toHaveBeenCalledWith("p7");
    expect((t.api.checkin as ReturnType<typeof vi.fn>).mock.calls.length).toBe(checkins);
    // a lesson or the settings are not for an admin to open in the learner's name
    t.go("#/lesson");
    expect(t.hash()).toBe("#/home");
    t.go("#/settings");
    expect(t.hash()).toBe("#/home");
    t.shell.supportExit.click();
    await flush();
    expect(t.hash()).toBe("#/admin");
    expect(t.shell.supportBar.hidden).toBe(true);
    expect(t.shell.root.dataset.support).toBeUndefined();
    t.go("#/home");
    await flush();
    expect(homeOf).toHaveBeenLastCalledWith("p1"); // the admin's own profile again
  });

  it("every button that would change something says so and does nothing", async () => {
    const t = setup({ saved: "p1" });
    t.coach.start();
    await flush();
    t.coach.viewProfile("p7", "Trung");
    await flush();
    t.shell.learnButton.click(); // "Nói tự do"
    await flush();
    t.click("[data-testid=topic-start]"); // a mission of the day
    await flush();
    t.click(".topic-skip");
    await flush();
    expect(t.lessonPort.start).not.toHaveBeenCalled();
    expect(t.api.skipMission).not.toHaveBeenCalled();
    expect(t.api.rules).not.toHaveBeenCalled();
    expect(t.shell.toast.textContent).toContain(READ_ONLY_NOTE);
  });

  it("a learner's report offers no rating to the admin", async () => {
    const rating = { open: vi.fn(), stars: () => undefined };
    const t = setup({ saved: "p1" });
    t.coach.start();
    await flush();
    t.coach.viewProfile("p7", "Trung");
    t.go("#/history/l1");
    await flush();
    expect(t.page.querySelector("[data-testid=rate-later]")).toBeNull();
    expect(rating.open).not.toHaveBeenCalled();
  });
});
