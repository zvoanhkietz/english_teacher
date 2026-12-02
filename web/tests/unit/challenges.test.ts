import { describe, expect, it, vi } from "vitest";
import type { LessonDetail } from "../../src/api/schemas";
import { lessonDetailSchema } from "../../src/api/schemas";
import { LEVELS } from "../../src/pages/levels";
import { renderReport, reportView } from "../../src/pages/report";
import { layoutRoad, ROAD_WIDTH, roadmapView, WIDE_ROAD_WIDTH } from "../../src/pages/roadmap";
import { renderCaptions } from "../../src/ui/captions";
import { challengeSheetView, openChallengeSheet } from "../../src/ui/challenge-sheet";
import { stageName } from "../../src/ui/dragon";
import { roundCardView } from "../../src/ui/round-card";

const rules = {
  type: "vocab_guess",
  scored: true,
  exam: false,
  howTo: [
    "Emma đọc định nghĩa.",
    "Đúng ngay: 10 điểm.",
    "Để đạt: Chơi đủ 6 vòng và đạt từ 65 điểm.",
  ],
  xp: [
    { text: "Đạt nhiệm vụ", delta: "+40" },
    { text: "Bỏ dở giữa chừng", delta: "−20" },
    { text: "Cùng một loại nhiệm vụ lần thứ 3 trong ngày", delta: "còn 50%" },
  ],
  note: "XP là điểm nỗ lực.",
};

describe("rules before a challenge", () => {
  it("splits XP rules into gains and losses", () => {
    const vm = challengeSheetView({ type: "vocab_guess", title: "Đồ dùng", why: "" }, rules);
    expect(vm.kind).toBe("Đoán từ");
    expect(vm.gains.map((r) => r.delta)).toEqual(["+40"]);
    expect(vm.losses.map((r) => r.delta)).toEqual(["−20", "còn 50%"]);
  });

  it("sets what it takes to pass apart from how to play, and shows what the mission pays", () => {
    const brief = { type: "vocab_guess", title: "Đồ dùng", why: "", xp: 40 };
    const vm = challengeSheetView(brief, rules);
    expect(vm.howTo).toEqual(["Emma đọc định nghĩa.", "Đúng ngay: 10 điểm."]);
    expect(vm.pass).toBe("Chơi đủ 6 vòng và đạt từ 65 điểm.");
    expect(vm.stake).toBe("+40 XP khi đạt");
    const host = document.createElement("div");
    openChallengeSheet(host, vm, vi.fn());
    expect(host.querySelector("[data-testid=pass-rule]")?.textContent).toContain("Chơi đủ 6 vòng");
    expect(host.querySelectorAll(".howto li")).toHaveLength(2);
    expect(host.querySelector(".today-xp")?.textContent).toBe("+40 XP khi đạt");
    // talking without a mission: nothing is judged, nothing is staked
    const free = challengeSheetView(
      { type: "free_talk", title: "Nói tự do", why: "" },
      { ...rules, howTo: ["Trò chuyện tự nhiên với Emma."] },
    );
    expect([free.pass, free.stake]).toEqual(["", ""]);
    host.replaceChildren();
    openChallengeSheet(host, free, vi.fn());
    expect(host.querySelector("[data-testid=pass-rule]")).toBeNull();
  });

  it("starts only on Bắt đầu; Escape or a click outside means later", () => {
    const host = document.createElement("div");
    const vm = challengeSheetView({ type: "quick_fire", title: "Nhanh", why: "Vì vui" }, rules);
    const onStart = vi.fn();
    const onCancel = vi.fn();
    const overlay = openChallengeSheet(host, vm, onStart, onCancel);
    expect(host.querySelector("[role=dialog]")?.getAttribute("aria-label")).toBe(
      "Phản xạ nhanh: Nhanh",
    );
    overlay.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(onCancel).toHaveBeenCalledOnce();
    expect(host.children).toHaveLength(0);
    openChallengeSheet(host, vm, onStart);
    (host.querySelector("[data-testid=challenge-start]") as HTMLButtonElement).click();
    expect(onStart).toHaveBeenCalledOnce();
    const again = openChallengeSheet(host, vm, onStart, onCancel);
    again.dispatchEvent(new MouseEvent("click"));
    expect(onCancel).toHaveBeenCalledTimes(2);
  });
});

describe("round cards", () => {
  const base = { item: "umbrella", maxPoints: 10, meaningVi: "cái ô", hints: 0, solved: true };

  it("say how each kind of round went", () => {
    expect(roundCardView({ ...base, kind: "vocab", points: 10, percent: null })).toMatchObject({
      tone: "good",
      score: "+10",
      title: "Đúng ngay!: umbrella",
      detail: "cái ô",
    });
    expect(
      roundCardView({ ...base, kind: "vocab", points: 6, hints: 2, percent: null }).title,
    ).toBe("Đúng sau 2 gợi ý: umbrella");
    expect(
      roundCardView({ ...base, kind: "vocab", points: 1, solved: false, percent: null }),
    ).toMatchObject({ tone: "low", title: "Đáp án: umbrella" });
    expect(roundCardView({ ...base, kind: "shadow", points: 6, percent: 64 })).toMatchObject({
      tone: "ok",
      score: "64%",
      title: "Độ khớp phát âm",
    });
    expect(
      roundCardView({ ...base, kind: "quick", points: 0, solved: false, percent: null }).title,
    ).toBe("Chưa đúng");
  });

  it("is shown as a quiet line in the chat, between the bubbles", () => {
    const root = document.createElement("div");
    const shown = roundCardView({ ...base, kind: "quick", points: 10, percent: null });
    renderCaptions(root, [
      { id: "u-1", who: "learner", lang: "en", text: "It is a dog." },
      {
        id: "r-1",
        who: "score",
        lang: "vi",
        text: shown.title,
        score: { tone: shown.tone, points: shown.score, detail: shown.detail },
      },
    ]);
    const line = root.querySelector('[data-testid="round-score"]');
    expect(line?.classList.contains("score")).toBe(true);
    expect(line?.querySelector(".text")?.textContent).toBe(shown.title);
    expect(line?.querySelector(".round-score")?.textContent).toBe("+10");
    expect(root.children).toHaveLength(2); // after the answer it belongs to
  });
});

describe("the challenge in the report", () => {
  it("lists every round with its points, also for a lesson too short to grade", () => {
    const parsed: LessonDetail = lessonDetailSchema.parse({
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "2026-12-01T10:00:00Z",
        endedAt: null,
        durationS: 80,
        status: "skipped",
        learnerTurns: 3,
        learnerSeconds: 10,
        recap: "",
        cefr: null,
      },
      turns: [],
      mistakes: [],
      report: {
        challenge: {
          score: 57,
          rounds: 2,
          passed: false,
          items: [
            { kind: "vocab", item: "umbrella", points: 10, max_points: 10, meaning_vi: "cái ô" },
            { kind: "shadow", item: "I like tea.", points: 8, max_points: 10, percent: 80 },
            // Emma said right; the examiner, after the lesson, found a grammar mistake
            {
              kind: "quick",
              item: "What did you do?",
              points: 4,
              max_points: 10,
              checked: "partly",
            },
          ],
        },
      },
    });
    const vm = reportView(parsed);
    expect(vm.overall).toBeNull();
    expect(vm.challenge?.rounds).toEqual([
      { title: "umbrella", detail: "cái ô · đúng ngay", points: "10/10" },
      { title: "I like tea.", detail: "Nói theo", points: "80%" },
      { title: "What did you do?", detail: "Giám khảo: đúng một phần", points: "4/10" },
    ]);
    const root = renderReport(vm, vi.fn());
    expect(root.querySelector("[data-testid=challenge]")?.textContent).toContain("Chưa đạt");
  });
});

describe("the road", () => {
  it("each stretch is a stage of the dragon, and wide screens zigzag further", () => {
    expect(LEVELS.map((l) => stageName(l.code))).toEqual([
      "Hatchling",
      "Fledgling",
      "Flyer",
      "Soarer",
      "Legend",
    ]);
    const skills = Array.from({ length: 8 }, (_, i) => ({
      id: `s${i}`,
      missionTypes: [],
      title: "S",
      strand: "speak" as const,
      percent: 0,
      mastered: false,
      locked: false,
    }));
    const block = {
      level: "A1",
      info: LEVELS[0] as (typeof LEVELS)[number],
      state: "open" as const,
      caption: "",
      current: true,
      mastered: 0,
      skills,
    };
    const narrow = layoutRoad([block]);
    const wide = layoutRoad([block], true);
    expect([narrow.width, wide.width]).toEqual([ROAD_WIDTH, WIDE_ROAD_WIDTH]);
    const spread = (nodes: typeof narrow.nodes, w: number) => {
      const xs = nodes.map((n) => n.x / w);
      return Math.max(...xs) - Math.min(...xs);
    };
    expect(spread(wide.nodes, wide.width)).toBeGreaterThan(spread(narrow.nodes, narrow.width));
    expect(Math.min(...narrow.nodes.map((n) => n.x))).toBeGreaterThanOrEqual(58); // stops fit
    const vm = roadmapView(
      {
        current: "A1",
        levels: [
          {
            level: "A1",
            state: "open",
            mastered: 0,
            skills: [
              {
                id: "a",
                missionTypes: ["free_talk"],
                strand: "speak",
                titleVi: "A",
                canDoEn: "can a",
                mastery: 0,
                ratings: 0,
                mastered: false,
              },
            ],
          },
        ],
      },
      null,
      null,
      true,
    );
    expect(vm.vehicle?.code).toBe("A1"); // the pin carries the hatchling
    expect(vm.width).toBe(WIDE_ROAD_WIDTH);
  });
});

describe("story and clarify games", () => {
  const base = { maxPoints: 10, meaningVi: "", hints: 0, percent: null };

  it("round cards say how the part or the question went", () => {
    expect(
      roundCardView({ ...base, kind: "story", item: "part 1", points: 10, solved: true }).title,
    ).toBe("Đoạn kể rất hay!");
    expect(
      roundCardView({ ...base, kind: "story", item: "p", points: 4, solved: true }).title,
    ).toBe("Kể dài hơn nữa nhé");
    expect(
      roundCardView({ ...base, kind: "story", item: "p", points: 2, solved: false }).title,
    ).toBe("Lạc khỏi câu chuyện");
    const asked = roundCardView({
      ...base,
      kind: "clarify",
      item: "Meet there.",
      points: 10,
      solved: true,
    });
    expect(asked).toMatchObject({ title: "Hỏi đúng chỗ!", detail: "Meet there.", tone: "good" });
    expect(
      roundCardView({ ...base, kind: "clarify", item: "x", points: 4, solved: true }).title,
    ).toBe("Hỏi chưa đúng chỗ");
  });

  it("the report shows what was said in each part and question", () => {
    const parsed = lessonDetailSchema.parse({
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "2026-12-01T10:00:00Z",
        endedAt: null,
        durationS: 300,
        status: "skipped",
        learnerTurns: 5,
        learnerSeconds: 60,
        recap: "",
        cefr: null,
      },
      turns: [],
      mistakes: [],
      report: {
        challenge: {
          score: 70,
          rounds: 2,
          passed: false,
          items: [
            { kind: "story", item: "part 1", points: 7, max_points: 10, said: "The dog ran away." },
            { kind: "clarify", item: "Meet there.", points: 10, max_points: 10, said: "Where?" },
          ],
        },
      },
    });
    expect(reportView(parsed).challenge?.rounds).toEqual([
      { title: "The dog ran away.", detail: "Đoạn kể", points: "7/10" },
      { title: "Meet there.", detail: "Bạn hỏi: Where?", points: "10/10" },
    ]);
  });
});
