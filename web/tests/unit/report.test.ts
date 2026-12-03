import { describe, expect, it, vi } from "vitest";
import type { Lesson, LessonDetail } from "../../src/api/schemas";
import { lessonDetailSchema } from "../../src/api/schemas";
import { historyView, renderHistory, trendSummary } from "../../src/pages/history";
import { homeView, renderHome } from "../../src/pages/home";
import {
  measuredFacts,
  practiceRow,
  renderReport,
  reportView,
  soundText,
} from "../../src/pages/report";
import { chartGeometry, lineChart } from "../../src/ui/chart";

const NOW = new Date(2026, 11, 2, 20, 30);
const lesson = (patch: Partial<Lesson> = {}): Lesson => ({
  id: "l1",
  profileId: "p1",
  startedAt: new Date(2026, 11, 2, 9, 5).toISOString(),
  endedAt: null,
  durationS: 605,
  status: "evaluated",
  learnerTurns: 12,
  learnerSeconds: 200,
  recap: "Bye!",
  cefr: "B1",
  overall: 78,
  speaking: 81,
  listening: 74,
  summaryVi: "Bạn nói tốt.",
  focusVi: ["Thì quá khứ"],
  parts: {},
  ...patch,
});
const metrics = {
  duration_s: 605,
  learner_turns: 12,
  learner_seconds: 200,
  words: 240,
  wpm: 96.4,
  mean_turn_words: 20,
  longest_turn_words: 30,
  clarity: 0.86,
  median_latency_ms: 1530,
  talk_share: 0.31,
  hints: 2,
  vi_turns: 1,
  repeat_requests: 0,
};
const scores = {
  overall: 78,
  speaking: 81,
  listening: 74,
  parts: { fluency: 70, accuracy: 75, comprehension: 90, reaction: 80, independence: 60 },
  partial: false,
  cap: null,
  notes: [] as string[],
};
const graded: LessonDetail = {
  lesson: lesson(),
  turns: [],
  mistakes: [],
  mission: null,
  xp: [],
  badges: [],
  evidence: [],
  metrics,
  report: {
    scores,
    ai: {
      cefr: "B1",
      summary_vi: "Bạn <b>nói</b> tốt.",
      strengths_vi: ["Tự tin"],
      focus_vi: ["Thì quá khứ"],
      new_words: [{ en: "deploy", vi: "triển khai" }],
      mission_done: null,
    },
    recurring: 1,
    challenge: null,
    mission: null,
  },
};

describe("lesson report", () => {
  it("shows the scores, what went well, what to practise and new words", () => {
    const vm = reportView(graded);
    expect(vm.state).toBe("evaluated");
    expect([vm.overall, vm.speaking, vm.listening]).toEqual([78, 81, 74]);
    expect(vm.speakingParts.map((p) => p.label)).toEqual(["Trôi chảy", "Chính xác"]);
    expect(vm.listeningParts.map((p) => p.key)).toEqual([
      "comprehension",
      "reaction",
      "independence",
    ]);
    expect(vm.canRegrade).toBe(false);
    const root = renderReport(vm, vi.fn());
    expect(root.querySelector("b")).toBeNull(); // model text is never HTML
    expect(root.textContent).toContain("deploy — triển khai");
    expect(root.textContent).toContain("Điểm mạnh");
    const bar = root.querySelector('[role="progressbar"]');
    expect(bar?.getAttribute("aria-valuenow")).toBe("81");
    expect(root.querySelector("[data-testid=regrade]")).toBeNull();
  });

  it("says why a lesson scored lower than its parts", () => {
    const notes = [
      "Bạn mở khung chat ở 100% số lượt: phần Nghe được tính như đọc.",
      "Bạn mới nói 20 giây: buổi này tối đa 25 điểm.",
    ];
    const low = {
      ...graded,
      report: {
        ...(graded.report as NonNullable<LessonDetail["report"]>),
        scores: { ...scores, overall: 25, cap: 25, notes, parts: { ...scores.parts, volume: 40 } },
      },
    };
    const vm = reportView(low);
    expect(vm.scoreNotes).toEqual(notes);
    expect(vm.speakingParts.map((p) => p.label)).toContain("Lượng nói");
    const root = renderReport(vm, vi.fn());
    expect(root.querySelectorAll("[data-testid=score-notes] li")).toHaveLength(2);
    expect(
      renderReport(reportView(graded), vi.fn()).querySelector("[data-testid=score-notes]"),
    ).toBeNull();
  });

  it("explains lessons being graded, too short, or not graded by AI", () => {
    const waiting = reportView({ ...graded, lesson: lesson({ status: "recorded" }), report: null });
    expect(waiting.state).toBe("grading");
    expect(waiting.note).toContain("đang chấm");
    const skipped = reportView({ ...graded, lesson: lesson({ status: "skipped" }), report: null });
    expect(skipped.note).toContain("quá ngắn");
    expect(skipped.canRegrade).toBe(false);
    const failed = reportView({
      ...graded,
      lesson: lesson({ status: "failed" }),
      report: {
        scores: { ...scores, partial: true },
        ai: null,
        recurring: 0,
        challenge: null,
        mission: null,
      },
    });
    expect(failed.overall).toBe(78);
    expect(failed.summary).toBe("");
    const onRegrade = vi.fn();
    const root = renderReport(failed, onRegrade);
    const button = root.querySelector("[data-testid=regrade]") as HTMLButtonElement;
    expect(button.textContent).toBe("Chấm lại");
    button.click();
    expect(onRegrade).toHaveBeenCalledOnce();
    expect(button.disabled).toBe(true);
    expect(renderReport(waiting, vi.fn()).querySelector(".skeleton")).not.toBeNull();
  });

  it("turns measured numbers into plain Vietnamese", () => {
    expect(measuredFacts(metrics)).toEqual([
      "12 lượt nói",
      "240 từ",
      "96 từ/phút",
      "nghe rõ 86%",
      "phản xạ 1,5 giây",
      "bạn nói 31% thời gian",
      "2 lần gợi ý",
      "1 lượt tiếng Việt",
    ]);
    expect(measuredFacts(null)).toEqual([]);
  });

  it("a broken report from the server degrades instead of failing the page", () => {
    const parsed = lessonDetailSchema.parse({
      lesson: lesson(),
      turns: [],
      mistakes: [],
      metrics: { learner_turns: 3 },
      report: {
        scores: { overall: 50, speaking: 50, listening: 50, parts: {}, partial: true },
        ai: { cefr: 7, focus_vi: "nope" },
      },
    });
    expect(parsed.metrics?.words).toBe(0);
    expect(parsed.report?.ai?.focus_vi).toEqual([]);
    expect(parsed.report?.ai?.cefr).toBe("");
    expect(lessonDetailSchema.parse({ ...parsed, report: "junk" }).report).toBeNull();
  });
});

describe("pronunciation practice in the report", () => {
  const said = [
    { text: "I think so.", tries: 2, first: 62, last: 88, weak: [] },
    { text: "He went home.", tries: 1, first: 70, last: 70, weak: ["t→∅", "θ→t"] },
    { text: "It is a bird.", tries: 3, first: 80, last: 55, weak: ["∅→ə"] },
  ];

  it("names what happened to a sound in plain words", () => {
    expect([soundText("θ→t"), soundText("t→∅"), soundText("∅→ə")]).toEqual([
      "/θ/ nghe như /t/",
      "mất âm /t/",
      "thừa âm /ə/",
    ]);
  });

  it("shows each sentence with its first and last try, and what is still off", () => {
    expect(said.map(practiceRow)).toEqual([
      {
        text: "I think so.",
        detail: "2 lần nói: 62% → 88% (đã sửa tốt hơn) · rõ",
        percent: "88%",
        tone: "good",
      },
      {
        text: "He went home.",
        detail: "1 lần nói · còn lệch: mất âm /t/, /θ/ nghe như /t/",
        percent: "70%",
        tone: "fair",
      },
      {
        text: "It is a bird.",
        detail: "3 lần nói: 80% → 55% · còn lệch: thừa âm /ə/",
        percent: "55%",
        tone: "weak",
      },
    ]);
  });

  it("is a section of the report, with the part of the score it makes", () => {
    const vm = reportView({ ...graded, pronunciation: said });
    const page = renderReport(vm, vi.fn());
    const box = page.querySelector("[data-testid=practice]");
    expect(box?.querySelectorAll("li")).toHaveLength(3);
    expect(box?.textContent).toContain("Luyện phát âm");
    expect(renderReport(reportView(graded), vi.fn()).querySelector("[data-testid=practice]")).toBe(
      null,
    );
    expect(measuredFacts({ ...metrics, pron_percent: 71.2, pron_sentences: 3 })).toContain(
      "phát âm đúng 71% (3 câu luyện)",
    );
  });

  it("has a speaker on each sentence that reads it in Emma's voice", async () => {
    const voice = vi.fn(async () => {
      throw new Error("offline"); // the browser's voice then reads: none in the test
    });
    const page = renderReport(reportView({ ...graded, pronunciation: said }), vi.fn(), voice);
    const speakers = page.querySelectorAll<HTMLButtonElement>("[data-testid=practice] .speak-btn");
    expect(speakers).toHaveLength(3);
    speakers[1]?.click();
    await Promise.resolve();
    expect(voice).toHaveBeenCalledWith("He went home.");
    // without a voice (an older caller) the sentences still show, with no speaker
    const plain = renderReport(reportView({ ...graded, pronunciation: said }), vi.fn());
    expect(plain.querySelector(".speak-btn")).toBeNull();
  });
});

describe("trend chart", () => {
  it("places points left to right and higher scores higher", () => {
    const geo = chartGeometry([0, 100]);
    expect(geo.points[0]?.x).toBeLessThan(geo.points[1]?.x ?? 0);
    expect(geo.points[1]?.y).toBeLessThan(geo.points[0]?.y ?? 0);
    expect(geo.path.startsWith("M")).toBe(true);
    expect(chartGeometry([50]).points).toHaveLength(1);
    const svg = lineChart(
      [
        { label: "a", value: 40 },
        { label: "b", value: 140 },
      ],
      "Điểm",
    );
    expect(svg.querySelector("title")?.textContent).toBe("Điểm: a 40, b 140");
    expect(svg.querySelectorAll("circle")).toHaveLength(2);
  });

  it("history shows the trend once there are two graded lessons", () => {
    const trend = [
      { lessonId: "a", startedAt: lesson().startedAt, overall: 60, speaking: 60, listening: 60 },
      { lessonId: "b", startedAt: lesson().startedAt, overall: 72, speaking: 70, listening: 75 },
    ];
    const data = { items: [lesson()], meta: { total: 1, page: 1, limit: 20 } };
    const vm = historyView(data, NOW, null, trend);
    expect(vm.trendText).toBe("Tăng 12 điểm qua 2 buổi gần nhất");
    expect(vm.rows[0]?.scoreText).toBe("78 điểm");
    const root = document.createElement("div");
    renderHistory(root, vm, { onOpenLesson: vi.fn(), onPage: vi.fn(), onRetry: vi.fn() });
    expect(root.querySelector("[data-testid=trend] svg")).not.toBeNull();
    expect(trendSummary([{ label: "a", value: 70 }])).toBe("");
    expect(
      trendSummary([
        { label: "a", value: 70 },
        { label: "b", value: 60 },
      ]),
    ).toContain("Giảm 10");
  });

  it("home shows the latest graded lesson and what to practise", () => {
    const home = {
      profile: {
        id: "p1",
        name: "Kiệt",
        kind: "adult" as const,
        occupation: "",
        interests: "",
        dailyGoalMin: 10,
        cefr: "B1",
        createdAt: "",
        keepAudio: false,
        goalCefr: null,
        goalMonths: 4,
        commitDays: 5,
      },
      recentLessons: [lesson({ id: "new", status: "recorded", overall: null }), lesson()],
      totalLessons: 2,
      suggestions: [],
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
    };
    const vm = homeView(home, NOW, null);
    expect(vm.last).toEqual({ id: "l1", score: 78, focus: ["Thì quá khứ"], parts: [] });
    expect(vm.lessons[0]?.scoreText).toBe("Đang chấm…");
    const root = document.createElement("div");
    const on = {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
    };
    renderHome(root, vm, on);
    const card = root.querySelector("[data-testid=last-lesson]");
    expect(card?.textContent).toContain("Thì quá khứ");
    (root.querySelector("[data-testid=last-lesson] button") as HTMLButtonElement).click();
    expect(on.onOpenLesson).toHaveBeenCalledWith("l1");
  });
});
