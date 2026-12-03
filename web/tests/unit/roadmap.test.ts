import { describe, expect, it, vi } from "vitest";
import type { Roadmap } from "../../src/api/schemas";
import { lessonDetailView, renderLessonDetail } from "../../src/pages/lesson-detail";
import { firstPerson, renderRoadmap, roadmapView } from "../../src/pages/roadmap";
import { missionCardView } from "../../src/ui/mission-card";

const skill = (id: string, patch = {}) => ({
  id,
  missionTypes: ["free_talk", "vocab_guess"],
  strand: "speak" as const,
  titleVi: `Kỹ năng ${id}`,
  canDoEn: "can do it",
  mastery: 0,
  ratings: 0,
  mastered: false,
  ...patch,
});
const roadmap: Roadmap = {
  current: "A2",
  levels: [
    {
      level: "A1",
      state: "done",
      mastered: 6,
      skills: [skill("a", { mastery: 90, ratings: 2, mastered: true })],
    },
    { level: "A2", state: "open", mastered: 0, skills: [skill("b", { mastery: 45, ratings: 1 })] },
    { level: "B1", state: "locked", mastered: 0, skills: [skill("c", { strand: "listen" })] },
  ],
};

describe("roadmap page", () => {
  it("lays out levels with their state and the skills' progress", () => {
    const vm = roadmapView(roadmap, null);
    expect(vm.levels.map((l) => [l.level, l.caption, l.current])).toEqual([
      ["A1", "Đã qua · 6/8", false],
      ["A2", "Đang đi · 0/8", true],
      ["B1", "Chưa mở", false],
    ]);
    expect(vm.levels[2]?.skills[0]).toMatchObject({ locked: true, strand: "listen" });
    expect(vm.selected).toBeNull();
    const root = document.createElement("div");
    const on = { onSelect: vi.fn(), onPractice: vi.fn(), onRetry: vi.fn() };
    renderRoadmap(root, vm, on);
    const b = root.querySelector("[data-skill=b]") as HTMLButtonElement;
    expect(b.getAttribute("aria-label")).toBe("Kỹ năng b, 45%");
    expect(root.querySelector("[data-skill=a]")?.classList.contains("mastered")).toBe(true);
    b.click();
    expect(on.onSelect).toHaveBeenCalledWith("b");
  });

  it("shows the chosen skill and offers to practise it, even when locked", () => {
    const vm = roadmapView(roadmap, null, "c");
    expect(vm.selected).toMatchObject({ title: "Kỹ năng c", locked: true });
    expect(vm.selected?.progressText).toBe("Chưa luyện lần nào");
    expect(roadmapView(roadmap, null, "a").selected?.progressText).toBe(
      "Thành thạo 90% sau 2 lần chấm · Đã đạt",
    );
    const root = document.createElement("div");
    const on = { onSelect: vi.fn(), onPractice: vi.fn(), onRetry: vi.fn() };
    renderRoadmap(root, vm, on);
    expect(root.textContent).toContain("Kỹ năng này chưa mở");
    (root.querySelector("[data-testid=practice-skill]") as HTMLButtonElement).click();
    expect(on.onPractice).toHaveBeenCalledWith("c", "free_talk");
    const choices = [...root.querySelectorAll(".practice-choice")].map((b) => b.textContent);
    expect(choices).toEqual(["Trò chuyện", "Đoán từ"]);
    (root.querySelectorAll(".practice-choice")[1] as HTMLButtonElement).click();
    expect(on.onPractice).toHaveBeenLastCalledWith("c", "vocab_guess");
    renderRoadmap(root, roadmapView(null, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
    expect(roadmapView(null, null).state).toBe("loading");
    expect(firstPerson("can introduce themselves: their family")).toBe(
      "I can introduce myself: my family",
    );
  });
});

describe("missions", () => {
  const mission = { id: "m", type: "listen_story", titleVi: "Chuyến đi", goalVi: "" };

  it("the card shows only during a lesson that has a mission", () => {
    expect(missionCardView(null, true, false).hidden).toBe(true);
    expect(missionCardView(mission, false, false).hidden).toBe(true);
    expect(missionCardView(mission, true, true).hidden).toBe(true);
    expect(missionCardView(mission, true, false)).toEqual({
      hidden: false,
      type: "listen_story",
      title: "Nghe kể chuyện: Chuyến đi",
      goal: "",
    });
    expect(missionCardView({ ...mission, type: "odd" }, true, false).title).toBe(
      "Nhiệm vụ: Chuyến đi",
    );
  });

  it("the lesson page says how the mission went", () => {
    const base = {
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "2026-12-01T10:00:00Z",
        endedAt: null,
        durationS: 300,
        status: "evaluated" as const,
        learnerTurns: 5,
        learnerSeconds: 60,
        recap: "",
        cefr: null,
        overall: null,
        speaking: null,
        listening: null,
        summaryVi: null,
        focusVi: [],
        parts: {},
      },
      turns: [],
      mistakes: [],
      metrics: null,
      report: null,
      mission: {
        id: "m",
        type: "role_play",
        skillId: "",
        skillTitleVi: "",
        titleEn: "Bank",
        titleVi: "Ở ngân hàng",
        whyVi: "",
        source: "roadmap",
        status: "done",
        kind: "long",
        xp: 100,
        band: 1,
        dueOn: null,
        slot: null,
        targetSkill: "",
        tries: 0,
        canRetry: false,
      },
      xp: [],
      badges: [],
      evidence: [],
    };
    const vm = lessonDetailView(base, new Date(), null);
    // a lesson graded before missions were judged: the verdict comes from the mission's status
    expect(vm.mission).toMatchObject({
      title: "Đóng vai: Ở ngân hàng",
      verdict: "passed",
      verdictText: "ĐẠT",
      done: true,
    });
    const failed = lessonDetailView(
      { ...base, mission: { ...base.mission, status: "failed" } },
      new Date(),
      null,
    );
    expect(failed.mission).toMatchObject({ verdictText: "CHƯA ĐẠT", done: false });
    const root = document.createElement("div");
    const on = {
      onBack: vi.fn(),
      onStart: vi.fn(),
      onRetry: vi.fn(),
      onRegrade: vi.fn(),
      onHome: vi.fn(),
    };
    renderLessonDetail(root, vm, on);
    const block = root.querySelector("[data-testid=mission-result]");
    expect(block?.textContent).toContain("Đóng vai: Ở ngân hàng");
    expect(block?.querySelector("[data-testid=mission-verdict]")?.textContent).toBe("ĐẠT");
    (root.querySelector("[data-testid=mission-result] button") as HTMLButtonElement).click();
    expect(on.onHome).toHaveBeenCalled();
  });
});
