import { describe, expect, it, vi } from "vitest";
import {
  clock,
  confirmEarlyEnd,
  DEFAULT_GOAL,
  missingText,
  progressView,
  qualified,
} from "../../src/ui/lesson-progress";
import { ledgerLine } from "../../src/ui/xp";

const c = (elapsedS: number, turns: number, rounds = 0, points = 0) => ({
  elapsedS,
  turns,
  rounds,
  points,
});

describe("lesson progress", () => {
  it("counts a lesson by time and turns, or by challenge rounds", () => {
    expect(clock(134.9)).toBe("2:14");
    expect(qualified(c(200, 5), DEFAULT_GOAL)).toBe(true);
    expect(qualified(c(200, 4), DEFAULT_GOAL)).toBe(false);
    expect(qualified(c(40, 2, 3), DEFAULT_GOAL)).toBe(true);
  });

  it("shows time, what is left, and when the lesson counts", () => {
    expect(progressView(c(0, 0), DEFAULT_GOAL, false).hidden).toBe(true);
    expect(progressView(c(90, 2), DEFAULT_GOAL, true)).toEqual({
      hidden: false,
      time: "1:30",
      detail: "2/5 lượt nói",
      percent: 45,
      done: false,
    });
    expect(progressView(c(200, 7), DEFAULT_GOAL, true)).toMatchObject({
      detail: "Đã đạt chuẩn",
      percent: 100,
      done: true,
    });
    expect(progressView(c(60, 2, 2, 18), DEFAULT_GOAL, true).detail).toBe("Vòng 2 · 18 điểm");
    expect(missingText(c(100, 3), DEFAULT_GOAL)).toBe("còn 1:20 và 2 lượt nói");
    expect(missingText(c(300, 9), DEFAULT_GOAL)).toBe("");
  });

  it("asks before ending early; staying is the default", () => {
    const host = document.createElement("div");
    document.body.append(host);
    const onEnd = vi.fn();
    confirmEarlyEnd(host, "còn 1:20", onEnd);
    expect(host.textContent).toContain("trừ 10 XP (còn 1:20 nữa là đạt)");
    expect(document.activeElement?.getAttribute("data-testid")).toBe("keep-learning");
    (host.querySelector("[data-testid=keep-learning]") as HTMLButtonElement).click();
    expect(onEnd).not.toHaveBeenCalled();
    expect(host.querySelector(".end-confirm")).toBeNull();
    confirmEarlyEnd(host, "", onEnd);
    confirmEarlyEnd(host, "", onEnd); // pressing the red button twice keeps one question
    expect(host.querySelectorAll(".end-confirm")).toHaveLength(1);
    (host.querySelector("[data-testid=end-anyway]") as HTMLButtonElement).click();
    expect(onEnd).toHaveBeenCalledOnce();
  });

  it("the ledger names the challenge reward", () => {
    const line = ledgerLine({
      lessonId: "l",
      reason: "challenge",
      detail: "63",
      delta: 16,
      applied: 16,
      levelAfter: 1,
      xpAfter: 16,
      at: "",
    });
    expect(line.text).toBe("Điểm thử thách 63");
  });
});
