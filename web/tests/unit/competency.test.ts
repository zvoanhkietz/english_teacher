import { describe, expect, it } from "vitest";
import {
  type AbilityShown,
  type CompetencyShown,
  competencyBody,
  competencyCardView,
  competencyRadar,
  type EvidenceShown,
  radarPoint,
  skillChangeList,
  skillChanges,
  skillRow,
} from "../../src/ui/competency";

const skill = (name: string, points: number, more: Partial<AbilityShown> = {}): AbilityShown => ({
  skill: name,
  points,
  band: ["A1", "A2", "B1", "B2", "C1", "C2"][Math.min(5, Math.floor(points / 100))] ?? "A1",
  measured: true,
  declining: false,
  atGate: false,
  lost: 0,
  lastEvidenceOn: "2026-12-01",
  ...more,
});

const LEARNER: CompetencyShown = {
  skills: [
    skill("listening", 205, { declining: true, lost: 12 }),
    skill("fluency", 150),
    skill("grammar", 142),
    skill("pronunciation", 0, { measured: false }),
    skill("vocabulary", 176),
    skill("interaction", 199, { atGate: true }),
  ],
  overall: 168,
  band: "A2",
};

describe("one skill", () => {
  it("shows its points and band", () => {
    expect(skillRow(skill("fluency", 150))).toMatchObject({
      label: "Lưu loát",
      value: "150",
      band: "A2",
      note: "",
      measured: true,
    });
  });

  it("has no number while it is still being measured", () => {
    const row = skillRow(skill("pronunciation", 240, { measured: false }));
    expect(row).toMatchObject({ value: "đang đo", band: "", points: 0, noteKind: "pending" });
  });

  it("says when it is sinking and by how much", () => {
    const row = skillRow(skill("listening", 205, { declining: true, lost: 12 }));
    expect(row.note).toBe("đang giảm (−12), cần ôn");
    expect(row.noteKind).toBe("declining");
  });

  it("says when only the exam can take it further", () => {
    expect(skillRow(skill("interaction", 199, { atGate: true })).note).toBe(
      "đỉnh A2: chờ thi lên Flyer",
    );
    expect(skillRow(skill("grammar", 599, { atGate: true, band: "C2" })).note).toBe("đỉnh C2");
  });
});

describe("the competency card", () => {
  it("always shows the whole road, A1 to C1, and keeps a C2 skill on the edge", () => {
    const vm = competencyCardView(LEARNER);
    expect(vm.overall).toBe("168");
    expect(vm.band).toBe("A2");
    expect(vm.scale).toBe(500);
    expect(vm.rings.map((r) => r.label)).toEqual(["A1", "A2", "B1", "B2", "C1"]);
    const top = competencyCardView({ ...LEARNER, skills: [skill("listening", 560)] });
    const svg = competencyRadar(top);
    const shape = svg.querySelector(".tri-shape")?.getAttribute("points") ?? "";
    // 560 points sit on the C1 ring (radius 88 from the centre at 130), not outside it
    expect(shape.split(" ")[0]).toBe("130.0,42.0");
  });

  it("a new learner sees that everything is still being measured", () => {
    const empty: CompetencyShown = {
      skills: LEARNER.skills.map((s) => ({ ...s, measured: false, points: 0 })),
      overall: null,
      band: null,
    };
    const vm = competencyCardView(empty);
    expect(vm.overall).toBe("đang đo");
    expect(vm.rows.every((r) => r.value === "đang đo")).toBe(true);
  });

  it("draws six corners, names every skill for screen readers, and marks unmeasured ones", () => {
    const svg = competencyRadar(competencyCardView(LEARNER));
    expect(svg.getAttribute("role")).toBe("img");
    expect(svg.querySelector("title")?.textContent).toContain("Nghe 205 B1");
    expect(svg.querySelector("title")?.textContent).toContain("Phát âm đang đo");
    expect(svg.querySelectorAll("circle.tri-dot")).toHaveLength(6);
    expect(svg.querySelectorAll("circle.pending")).toHaveLength(1);
    // each ring is labelled with its level, A1 in the middle to C1 outside
    expect([...svg.querySelectorAll("text.radar-ring")].map((t) => t.textContent)).toEqual([
      "A1",
      "A2",
      "B1",
      "B2",
      "C1",
    ]);
    expect(svg.querySelector(".tri-shape")?.getAttribute("points")?.split(" ")).toHaveLength(6);
  });

  it("places corners around the centre, the first one straight up", () => {
    const up = radarPoint(0, 6, 1);
    expect(up.x).toBeCloseTo(130);
    expect(up.y).toBeLessThan(130);
    const down = radarPoint(3, 6, 1);
    expect(down.y).toBeGreaterThan(130);
    expect(radarPoint(1, 6, 0)).toEqual({ x: 130, y: 130 });
  });

  it("renders rows as text, with the note that competency is not XP", () => {
    const host = document.createElement("div");
    host.append(...competencyBody(LEARNER));
    expect(host.querySelectorAll(".skill-row")).toHaveLength(6);
    expect(host.querySelector('[data-skill="listening"] .skill-note.declining')?.textContent).toBe(
      "đang giảm (−12), cần ôn",
    );
    expect(host.querySelector('[data-skill="pronunciation"] .skill-value')?.textContent).toBe(
      "đang đo",
    );
    expect(host.querySelector(".competency-note")?.textContent).toContain("không tăng theo XP");
  });
});

const evidence = (more: Partial<EvidenceShown>): EvidenceShown => ({
  skill: "fluency",
  source: "measured",
  detail: "96 từ/phút",
  weight: 0.5,
  value: 200,
  before: 150,
  after: 156,
  ...more,
});

describe("what a lesson did to the skills", () => {
  it("is one line per skill, in the usual order, with what was measured", () => {
    const changes = skillChanges([
      evidence({}),
      evidence({
        source: "ai_free",
        detail: "Nói thành câu dài",
        weight: 0.3,
        before: 156,
        after: 158,
      }),
      evidence({ skill: "listening", detail: "", weight: 0.1, before: 205, after: 203 }),
    ]);
    expect(changes.map((c) => c.key)).toEqual(["listening", "fluency"]);
    expect(changes[1]).toMatchObject({
      label: "Lưu loát",
      delta: "+8",
      direction: "up",
      details: ["96 từ/phút", "Nói thành câu dài"],
      trust: "bằng chứng tốt",
    });
    expect(changes[0]).toMatchObject({ delta: "−2", direction: "down", trust: "bằng chứng yếu" });
  });

  it("says when nothing moved, and shows nothing for a lesson without evidence", () => {
    expect(skillChanges([evidence({ before: 150, after: 150, weight: 0.3 })])[0]).toMatchObject({
      delta: "0",
      direction: "same",
      trust: "bằng chứng vừa",
    });
    expect(skillChangeList([])).toBeNull();
    const list = skillChangeList([evidence({})]);
    expect(list?.querySelector(".skill-delta.up")?.textContent).toBe("+6");
    expect(list?.textContent).toContain("Năng lực sau buổi này");
  });
});
