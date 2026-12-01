import { describe, expect, it, vi } from "vitest";
import { ApiClient } from "../../src/api/client";
import type { Course, Quote, Wallet } from "../../src/api/course-schemas";
import { coursesSchema, walletSchema } from "../../src/api/course-schemas";
import type { Home, Profile } from "../../src/api/schemas";
import { homeSchema } from "../../src/api/schemas";
import { Coach, type CoachApi } from "../../src/coach";
import { courseActions, markSeen, seenStatements, unseenSettled } from "../../src/course-flow";
import { homeView, renderHome } from "../../src/pages/home";
import { renderSettings, settingsView, withoutGoal } from "../../src/pages/settings";
import { renderWallet, walletView } from "../../src/pages/wallet";
import {
  abandonQuestion,
  courseBody,
  courseCardView,
  NO_COURSE_ACTIONS,
  runningCourseView,
} from "../../src/ui/course";
import { addDays, clampChoice, daysBetween, extendView } from "../../src/ui/course-extend";
import { openRegisterSheet, quoteView } from "../../src/ui/course-register";
import { el } from "../../src/ui/dom";
import { missionResultView } from "../../src/ui/mission-result";
import { buildShell, renderShell } from "../../src/ui/shell";
import { credit, signedCredit, statementCard, statementView } from "../../src/ui/statement";
import { walletLine } from "../../src/ui/wallet";
import { ledgerLine } from "../../src/ui/xp";

const NNBSP = " ";
const n = (s: string) => s.replaceAll(NNBSP, " ");
const flush = async () => {
  for (let i = 0; i < 8; i++) await Promise.resolve();
};

const running: Course = {
  id: "c1",
  goalCefr: "B1",
  months: 4,
  daysPerWeek: 5,
  tuition: 6000,
  startedOn: "2026-12-01",
  endsOn: "2027-03-30",
  status: "active",
  extraDays: 0,
  attempts: 0,
  maxAttempts: 2,
  bestScore: null,
  daysLeft: 118,
  aiFees: 30,
  fundLeft: 5970,
  missionsPassed: 12,
  missionsNeeded: 257,
  examOpen: false,
  examOpensOn: "2027-03-16",
  canExtend: true,
  extendUntilMax: "2027-04-30",
  extendFee: 600,
  passMark: 70,
  statement: null,
  settledAt: null,
};
const passed: Course = {
  ...running,
  id: "c0",
  status: "passed",
  tuition: 3000,
  statement: {
    outcome: "passed",
    lines: [
      { labelVi: "Học phí đã nạp", amount: 3000 },
      { labelVi: "Phí hệ thống (10%)", amount: -300 },
      { labelVi: "Phí thi lại (10%)", amount: -300 },
      { labelVi: "Phí dùng AI (60 buổi)", amount: -600 },
      { labelVi: "Không hoàn thành nhiệm vụ (95% nhiệm vụ)", amount: -84 },
      { labelVi: "Kết quả thi 80 điểm", amount: -172 },
    ],
    refund: 1544,
    reasonVi: "Đạt bài thi cuối khoá, 80 điểm",
  },
  settledAt: "2027-03-20T10:00:00+00:00",
};
const abandoned: Course = {
  ...running,
  id: "c2",
  status: "abandoned",
  statement: {
    outcome: "abandoned",
    lines: [
      { labelVi: "Học phí đã nạp", amount: 6000 },
      { labelVi: "Phí hệ thống (10%)", amount: -600 },
      { labelVi: "Không đạt mục tiêu khoá học", amount: -5400 },
    ],
    refund: 0,
    reasonVi: "Không hoàn credit: đã bỏ cuộc, không thi",
  },
};
const quote: Quote = {
  goalCefr: "B1",
  months: 4,
  daysPerWeek: 5,
  monthly: 1500,
  tuition: 6000,
  balance: 20000,
  enough: true,
  endsOn: "2027-03-30",
};
const wallet: Wallet = {
  balance: 14000,
  creditVnd: 1000,
  events: [
    {
      id: 2,
      kind: "course_deposit",
      amount: -6000,
      balanceAfter: 14000,
      courseId: "c1",
      detail: "Khoá B1, 4 tháng",
      at: "2026-12-01T03:00:00+00:00",
    },
    {
      id: 1,
      kind: "grant",
      amount: 20000,
      balanceAfter: 20000,
      courseId: null,
      detail: "Credit tặng khi dùng thử",
      at: "2026-12-01T02:00:00+00:00",
    },
  ],
  more: true,
};

describe("credit numbers", () => {
  it("are written with thin spaces and real minus signs", () => {
    expect(n(credit(18800))).toBe("18 800");
    expect(n(signedCredit(3000))).toBe("+3 000");
    expect(n(signedCredit(-300))).toBe("−300");
    expect(signedCredit(0)).toBe("0");
  });
});

describe("the course card", () => {
  it("explains how a course works and offers to register when none runs", () => {
    const vm = courseCardView(null, 20000);
    expect(vm.mode).toBe("none");
    const register = vi.fn();
    const host = el("div", {}, courseBody(vm, { ...NO_COURSE_ACTIONS, onRegister: register }));
    expect(n(host.textContent ?? "")).toContain("Ví: 20 000 credit (≈ 20 000 000 đ)");
    expect(host.textContent).toContain("10 credit phí dùng AI");
    expect(host.textContent).toContain("không hoàn");
    expect(host.textContent).not.toContain("mô phỏng");
    (host.querySelector("[data-testid=course-register]") as HTMLButtonElement).click();
    expect(register).toHaveBeenCalledOnce();
  });

  it("shows the fund, the AI fees, the missions and when the exam opens", () => {
    const vm = runningCourseView(running);
    expect(vm.title).toBe("Khoá B1 · 4 tháng");
    expect(n(vm.fundText)).toBe("Quỹ còn 5 970 / 6 000 credit");
    expect(vm.fundPercent).toBe(100);
    expect(vm.aiText).toBe("Phí dùng AI: 30 credit (3 buổi)");
    expect(vm.missionsText).toBe("Nhiệm vụ đạt: 12 / 257");
    expect(vm.examText).toBe("Mở thi từ 16/03.");
    expect(vm.extendText).toBe("Gia hạn (−600 credit)");
    const on = { ...NO_COURSE_ACTIONS, onExtend: vi.fn(), onAbandon: vi.fn() };
    const host = el("div", {}, courseBody(vm, on));
    expect(host.querySelector("[data-testid=course-exam]")).toBeNull();
    (host.querySelector("[data-testid=course-extend]") as HTMLButtonElement).click();
    (host.querySelector("[data-testid=course-abandon]") as HTMLButtonElement).click();
    expect(on.onExtend).toHaveBeenCalledOnce();
    expect(on.onAbandon).toHaveBeenCalledOnce();
    expect(host.querySelectorAll("[role=progressbar]")).toHaveLength(2);
  });

  it("offers the final exam once it is open, and says what is left", () => {
    const open = { ...running, examOpen: true, examOpensOn: null, attempts: 1, bestScore: 62 };
    const vm = runningCourseView({ ...open, canExtend: false, daysLeft: 3 });
    expect([vm.examText, vm.attemptsText, vm.extendText, vm.tone]).toEqual([
      "Đã mở thi cuối khoá (cần 70 điểm).",
      "Lượt thi: 1/2 · điểm cao nhất 62",
      null,
      "coral",
    ]);
    const exam = vi.fn();
    const host = el("div", {}, courseBody(vm, { ...NO_COURSE_ACTIONS, onExam: exam }));
    (host.querySelector("[data-testid=course-exam]") as HTMLButtonElement).click();
    expect(exam).toHaveBeenCalledOnce();
    expect(runningCourseView({ ...running, examOpensOn: null, attempts: 2 }).examText).toBe(
      "Đã thi hết lượt.",
    );
  });

  it("asks twice before giving up and says nothing comes back", () => {
    const q = abandonQuestion(running);
    expect(q.lines.join(" ")).toContain("KHÔNG được hoàn credit");
    expect(n(q.lines[1] ?? "")).toContain("6 000 credit");
  });
});

describe("the statement", () => {
  it("lists every line and what goes back to the wallet", () => {
    const vm = statementView(passed);
    expect(vm?.outcome).toBe("Hoàn thành khoá học");
    expect(vm?.lines.map((l) => n(l.amountText))).toEqual([
      "+3 000",
      "−300",
      "−300",
      "−600",
      "−84",
      "−172",
    ]);
    expect(n(vm?.refundText ?? "")).toBe("1 544 credit");
    if (vm === null) throw new Error("no statement");
    const card = statementCard(vm);
    expect(card.querySelectorAll("tbody tr")).toHaveLength(6);
    expect(n(card.querySelector("[data-testid=statement-refund]")?.textContent ?? "")).toBe(
      "1 544 credit",
    );
    expect(statementView(running)).toBeNull();
  });

  it("puts the reason first when nothing comes back", () => {
    const vm = statementView(abandoned);
    if (vm === null) throw new Error("no statement");
    expect([vm.nothing, vm.tone, vm.outcome]).toEqual([true, "coral", "Đã bỏ khoá học"]);
    const done = vi.fn();
    const card = statementCard(vm, done);
    const reason = card.querySelector("[data-testid=statement-reason]");
    expect(reason?.classList.contains("strong")).toBe(true);
    expect(card.children[1]).toBe(reason);
    expect(reason?.textContent).toContain("đã bỏ cuộc");
    (card.querySelector("button") as HTMLButtonElement).click();
    expect(done).toHaveBeenCalledOnce();
  });

  it("a final exam names itself in the report", () => {
    const vm = missionResultView({
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "",
        endedAt: null,
        durationS: 600,
        status: "evaluated",
        learnerTurns: 12,
        learnerSeconds: 300,
        recap: "",
        cefr: null,
        overall: 70,
        speaking: 70,
        listening: 70,
        summaryVi: null,
        focusVi: [],
      },
      turns: [],
      mistakes: [],
      metrics: null,
      report: {
        mission: {
          type: "free_talk",
          kind: "final",
          band: 2,
          stake: 400,
          passed: false,
          score: 55,
          threshold: 70,
          excellent: false,
          abandoned: false,
          reduced: false,
          scored: true,
          why_vi: "Được 55 điểm, cần 70",
        },
      },
      mission: {
        id: "x",
        type: "free_talk",
        skillId: "",
        skillTitleVi: "",
        titleEn: "Final exam (B1)",
        titleVi: "Thi cuối khoá B1",
        whyVi: "",
        source: "exam",
        status: "failed",
        kind: "final",
        xp: 400,
        band: 2,
        dueOn: null,
        slot: null,
        targetSkill: "c1",
      },
      xp: [],
      badges: [],
      evidence: [],
    } as never);
    expect(vm?.title).toBe("Thi cuối khoá");
    expect(vm?.why).toContain("thi lại mất 10% học phí");
    const line = (reason: string) =>
      ledgerLine({
        lessonId: null,
        reason,
        detail: "",
        delta: 0,
        applied: 0,
        levelAfter: 1,
        xpAfter: 0,
        at: "",
      }).text;
    expect([line("final_passed"), line("final_failed")]).toEqual([
      "Đạt bài thi cuối khoá",
      "Chưa đạt bài thi cuối khoá",
    ]);
  });
});

describe("registering a course", () => {
  it("shows the price and stops when the wallet is short", () => {
    expect(n(quoteView(quote).tuitionText)).toBe("Học phí: 6 000 credit (≈ 6 000 000 đ)");
    expect(n(quoteView(quote).afterText)).toBe("Ví sau khi nạp: 14 000 credit");
    const short = quoteView({ ...quote, balance: 500, enough: false });
    expect(n(short.warning)).toBe("Không đủ credit: ví có 500, cần 6 000.");
  });

  it("asks the price for each choice, then pays", async () => {
    const host = document.createElement("div");
    const ask = vi.fn(async (c: { months: number }) => ({ ...quote, months: c.months }));
    const onConfirm = vi.fn();
    openRegisterSheet(host, { quote: ask, onConfirm });
    await flush();
    expect(ask).toHaveBeenCalledWith({ goalCefr: "B1", months: 4, daysPerWeek: 5 });
    const months = host.querySelector("[data-testid=course-months]") as HTMLSelectElement;
    months.value = "2";
    months.dispatchEvent(new Event("change"));
    await flush();
    expect(ask).toHaveBeenLastCalledWith({ goalCefr: "B1", months: 2, daysPerWeek: 5 });
    const pay = host.querySelector("[data-testid=course-pay]") as HTMLButtonElement;
    expect(pay.disabled).toBe(false);
    pay.click();
    expect(onConfirm).toHaveBeenCalledWith({ goalCefr: "B1", months: 2, daysPerWeek: 5 });
    expect(host.querySelector("[data-testid=register-sheet]")).toBeNull();
  });

  it("cannot pay when the wallet is short", async () => {
    const host = document.createElement("div");
    openRegisterSheet(host, {
      quote: async () => ({ ...quote, balance: 10, enough: false }),
      onConfirm: vi.fn(),
    });
    await flush();
    expect((host.querySelector("[data-testid=course-pay]") as HTMLButtonElement).disabled).toBe(
      true,
    );
    expect(host.querySelector("[data-testid=quote-short]")).not.toBeNull();
  });
});

describe("the wallet", () => {
  it("names every line and lists past courses with their statements", () => {
    expect(walletLine(wallet.events[0] as Wallet["events"][number])).toMatchObject({
      label: "Nạp vào khoá học",
      detail: "Khoá B1, 4 tháng",
      kind: "loss",
    });
    expect(
      walletLine({ ...(wallet.events[1] as Wallet["events"][number]), kind: "who_knows" }).label,
    ).toBe("Thay đổi credit khác");
    const courses = { current: running, history: [passed, abandoned] };
    const vm = walletView(wallet, courses, null, "c0");
    expect(n(vm.balanceText)).toBe("14 000 credit");
    expect(vm.past.map((p) => p.outcome)).toEqual(["Hoàn thành khoá học", "Đã bỏ khoá học"]);
    expect(vm.open?.courseId).toBe("c0");
    const root = document.createElement("div");
    const on = { onMore: vi.fn(), onOpenCourse: vi.fn(), onRetry: vi.fn() };
    renderWallet(root, vm, on);
    expect(root.querySelectorAll("[data-testid=wallet-ledger] li")).toHaveLength(2);
    expect(root.querySelector("[data-testid=statement]")).not.toBeNull();
    (root.querySelector("[data-course=c2]") as HTMLButtonElement).click();
    expect(on.onOpenCourse).toHaveBeenCalledWith("c2");
    (root.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    expect(on.onMore).toHaveBeenCalledOnce();
    const failed = walletView(null, null, "Lỗi");
    renderWallet(root, failed, on);
    expect(root.textContent).toContain("Lỗi");
  });

  it("parses what the server sends, tolerating an older one", () => {
    expect(walletSchema.parse({ balance: 5 }).events).toEqual([]);
    expect(coursesSchema.parse({ history: [{ broken: true }] })).toEqual({
      current: null,
      history: [],
    });
  });

  it("shows the balance in the top bar", () => {
    const shell = buildShell(el("main"));
    const base = {
      route: "home" as const,
      profileName: "Kiet",
      profileInitial: "K",
      profileHue: 0,
      lessonActive: false,
      xp: null,
    };
    renderShell(shell, { ...base, balance: 18800 });
    expect(shell.walletChip.hidden).toBe(false);
    expect(n(shell.walletChip.textContent ?? "")).toBe("18 800 credit");
    expect(n(shell.walletChip.title)).toBe("≈ 18 800 000 đ");
    renderShell(shell, { ...base, balance: null });
    expect(shell.walletChip.hidden).toBe(true);
  });
});

describe("the course flow", () => {
  it("remembers which statements were shown", () => {
    const store = window.localStorage;
    store.clear();
    expect(unseenSettled({ current: null, history: [passed] }, seenStatements(store))?.id).toBe(
      "c0",
    );
    markSeen(store, "c0");
    expect(unseenSettled({ current: null, history: [passed] }, seenStatements(store))).toBeNull();
    store.setItem("tutor.seenStatements", "not json");
    expect(seenStatements(store).size).toBe(0);
    expect(seenStatements(null).size).toBe(0);
  });

  it("extends and gives up only after a confirmation", async () => {
    const host = document.createElement("div");
    const api = {
      extendCourse: vi.fn(async () => running),
      abandonCourse: vi.fn(async () => abandoned),
    };
    const deps = { host, api, toast: vi.fn(), refresh: vi.fn(), startMission: vi.fn() };
    const on = courseActions("p1", running, deps);
    on.onAbandon();
    expect(host.querySelector("[data-testid=confirm]")?.textContent).toContain("KHÔNG");
    (host.querySelector("[data-testid=confirm-no]") as HTMLButtonElement).click();
    expect(api.abandonCourse).not.toHaveBeenCalled();
    on.onExtend();
    const sheet = host.querySelector("[data-testid=extend]") as HTMLElement;
    expect(sheet.textContent).toContain("muộn nhất tới 30/04/2027");
    expect(sheet.textContent).toContain("dù gia hạn bao nhiêu ngày");
    const days = sheet.querySelector("[data-testid=extend-days]") as HTMLInputElement;
    const until = sheet.querySelector("[data-testid=extend-until]") as HTMLInputElement;
    expect([days.value, until.value]).toEqual(["7", "2027-04-06"]); // a week by default
    days.value = "10";
    days.dispatchEvent(new Event("input"));
    expect(until.value).toBe("2027-04-09"); // the date follows the days
    until.value = "2027-04-20";
    until.dispatchEvent(new Event("change"));
    expect(days.value).toBe("21"); // and the days follow the date
    days.value = "90";
    days.dispatchEvent(new Event("input"));
    expect([days.value, until.value]).toEqual(["31", "2027-04-30"]); // never past a month
    [...sheet.querySelectorAll<HTMLButtonElement>(".chip")]
      .find((b) => b.textContent === "+14 ngày")
      ?.click();
    (sheet.querySelector("[data-testid=confirm-yes]") as HTMLButtonElement).click();
    await flush();
    expect(api.extendCourse).toHaveBeenCalledWith("p1", "2027-04-13");
    expect(deps.toast).toHaveBeenCalledWith("Đã gia hạn 14 ngày, tới 13/04/2027.");
    expect(deps.refresh).toHaveBeenCalled();
  });

  it("works out days and dates across months and years", () => {
    expect(addDays("2027-01-30", 3)).toBe("2027-02-02");
    expect(addDays("2027-12-30", 5)).toBe("2028-01-04");
    expect(daysBetween("2027-02-28", "2027-03-28")).toBe(28);
    const view = extendView({ ...running, endsOn: "2027-01-31", extendUntilMax: "2027-02-28" });
    expect(view.maxDays).toBe(28);
    expect(view.quick.map((q) => q.label)).toEqual(["+7 ngày", "+14 ngày", "+1 tháng"]);
    expect(clampChoice(view, 0)).toEqual({ days: 1, until: "2027-02-01" });
  });

  it("opens the final exam as a mission, or says why not", async () => {
    const host = document.createElement("div");
    const exam = { id: "x1", kind: "final" };
    const api = { courseExam: vi.fn(async () => exam as never) };
    const deps = { host, api, toast: vi.fn(), refresh: vi.fn(), startMission: vi.fn() };
    courseActions("p1", running, deps).onExam();
    await flush();
    expect(deps.startMission).toHaveBeenCalledWith(exam);
    api.courseExam.mockRejectedValueOnce(new Error("boom"));
    courseActions("p1", running, deps).onExam();
    await flush();
    expect(deps.toast).toHaveBeenCalledWith("Không thực hiện được. Bạn thử lại nhé.");
  });
});

describe("settings during a course", () => {
  const profile: Profile = {
    id: "p1",
    name: "Kiet",
    kind: "adult",
    occupation: "",
    interests: "",
    dailyGoalMin: 10,
    cefr: null,
    createdAt: "",
    keepAudio: false,
    goalCefr: "B1",
    goalMonths: 4,
    commitDays: 5,
  };

  it("keeps the goal read-only and never sends it", () => {
    const root = document.createElement("div");
    const onSave = vi.fn();
    const on = { onSave, onExport: vi.fn(), onDelete: vi.fn(), onRetry: vi.fn(), onLook: vi.fn() };
    renderSettings(root, settingsView(profile, null, "", null, true), on);
    expect(root.querySelector("[data-testid=course-lock]")).not.toBeNull();
    expect((root.querySelector("[data-testid=commit-days]") as HTMLSelectElement).disabled).toBe(
      true,
    );
    (root.querySelector("[data-testid=settings-form]") as HTMLFormElement).requestSubmit();
    const sent = onSave.mock.calls[0]?.[0];
    expect(sent).not.toHaveProperty("goalCefr");
    expect(sent).not.toHaveProperty("commitDays");
    expect(withoutGoal({ ...sent, goalCefr: "C1", goalMonths: 2, commitDays: 3 })).toEqual(sent);
  });
});

describe("home and the coach", () => {
  const kiet: Profile = {
    id: "p1",
    name: "Kiet",
    kind: "adult",
    occupation: "",
    interests: "",
    dailyGoalMin: 10,
    cefr: null,
    createdAt: "",
    keepAudio: false,
    goalCefr: null,
    goalMonths: 4,
    commitDays: 5,
  };
  const home: Home = homeSchema.parse({
    profile: kiet,
    recentLessons: [],
    totalLessons: 2,
    balance: 20000,
    course: null,
  });

  it("the home page has the course card", () => {
    const vm = homeView(home, new Date(2026, 11, 2), null);
    expect(vm.course?.mode).toBe("none");
    const root = document.createElement("div");
    renderHome(root, vm, {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
    });
    expect(root.querySelector("[data-testid=course]")?.textContent).toContain("Khoá học");
    const old = homeView(
      homeSchema.parse({ profile: kiet, recentLessons: [], totalLessons: 2 }),
      new Date(),
      null,
    );
    expect(old.course).toBeNull(); // an older server has no wallet
  });

  it("shows a course's statement once after it ended, and the wallet page", async () => {
    window.localStorage.clear();
    const shell = buildShell(el("main"));
    let hash = "#/home";
    const api = {
      home: vi.fn(async () => home),
      checkin: vi.fn(async () => ({ changes: [], game: null, declining: [] })),
      courses: vi.fn(async () => ({ current: null, history: [abandoned] })),
      wallet: vi.fn(async (_id: string, before?: number) =>
        before ? { ...wallet, events: [], more: false } : wallet,
      ),
    } as unknown as CoachApi;
    const coach = new Coach({
      shell,
      api,
      lesson: { setProfile: vi.fn(), start: vi.fn(), setVisible: vi.fn(), isActive: () => false },
      nav: {
        get: () => hash,
        set: (h) => {
          hash = h;
        },
      },
      session: { load: () => "p1", save: vi.fn() },
      now: () => new Date(2026, 11, 2),
      store: window.localStorage,
    });
    coach.start();
    await flush();
    await flush();
    const card = shell.page.querySelector("[data-testid=statement]");
    expect(card?.textContent).toContain("đã bỏ cuộc");
    expect(n(shell.walletChip.textContent ?? "")).toBe("20 000 credit");
    (shell.page.querySelector("[data-testid=statement] button") as HTMLButtonElement).click();
    expect(shell.page.querySelector("[data-testid=statement]")).toBeNull();
    hash = "#/wallet";
    coach.onHashChange();
    await flush();
    await flush();
    expect(n(shell.page.querySelector("[data-testid=wallet-balance]")?.textContent ?? "")).toBe(
      "14 000 credit",
    );
    (shell.page.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    await flush();
    await flush();
    expect(api.wallet).toHaveBeenLastCalledWith("p1", 1);
    expect(shell.page.querySelectorAll("[data-testid=wallet-ledger] li")).toHaveLength(2);
  });
});

describe("the API calls for the wallet and courses", () => {
  it("uses the course and wallet endpoints", async () => {
    const reply = (data: unknown) =>
      ({
        status: 200,
        ok: true,
        json: async () => ({ success: true, data, error: null, meta: null }),
      }) as unknown as Response;
    const answers = [
      reply(wallet),
      reply(quote),
      reply({ current: running, history: [] }),
      reply(running),
      reply(running),
      reply({
        id: "x1",
        type: "free_talk",
        skillId: "",
        skillTitleVi: "",
        titleEn: "",
        titleVi: "",
        whyVi: "",
        source: "exam",
        status: "suggested",
        kind: "final",
      }),
      reply(abandoned),
    ];
    const fetch = vi.fn(async (_url: string, _init: RequestInit) => answers.shift() as Response);
    const api = new ApiClient({ fetch, fetchToken: async () => "tok" });
    expect((await api.wallet("p1", 7)).balance).toBe(14000);
    expect((await api.quote("p1", { goalCefr: "B1", months: 4, daysPerWeek: 5 })).tuition).toBe(
      6000,
    );
    expect((await api.courses("p1")).current?.id).toBe("c1");
    await api.startCourse("p1", { goalCefr: "B1", months: 4, daysPerWeek: 5 });
    await api.extendCourse("p1", "2027-04-09");
    expect((await api.courseExam("p1")).kind).toBe("final");
    expect((await api.abandonCourse("p1")).status).toBe("abandoned");
    expect(fetch.mock.calls.map(([url, init]) => [init.method, url])).toEqual([
      ["GET", "/api/profiles/p1/wallet?limit=20&before=7"],
      ["GET", "/api/profiles/p1/course/quote?goal=B1&months=4&days=5"],
      ["GET", "/api/profiles/p1/course"],
      ["POST", "/api/profiles/p1/course"],
      ["POST", "/api/profiles/p1/course/extend"],
      ["POST", "/api/profiles/p1/course/exam"],
      ["POST", "/api/profiles/p1/course/abandon"],
    ]);
  });
});
