import { describe, expect, it, vi } from "vitest";
import {
  clock,
  confirmEarlyEnd,
  DEFAULT_GOAL,
  earlyEndText,
  goalFor,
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
    expect(clock(10800)).toBe("3:00:00"); // a chat may last the day's 3 hours
    expect(clock(3725)).toBe("1:02:05");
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
    // a free talk shows how long it may last, and never more than that
    expect(progressView(c(192, 2), DEFAULT_GOAL, true, 900).time).toBe("3:12 / 15:00");
    expect(progressView(c(950, 9), DEFAULT_GOAL, true, 900).time).toBe("15:00 / 15:00");
    expect(missingText(c(100, 3), DEFAULT_GOAL)).toBe("còn 1:20 và 2 lượt nói");
    expect(missingText(c(300, 9), DEFAULT_GOAL)).toBe("");
  });

  it("a conversation mission is reached when the server says so, not at its turns", () => {
    // 17 turns of the 6 asked, but 34% of the talking where 35% passes: the screen said
    // "Đã đạt chuẩn", the learner left, and the mission had not passed (2026-12-05)
    const goal = goalFor(DEFAULT_GOAL, { turns: 6, rounds: 0 });
    const short = {
      share: 34,
      needShare: 35,
      reached: false,
      missing: "bạn nói 34% thời gian (cần 35%)",
    };
    const talking = { ...c(340, 17), talk: short };
    expect(qualified(c(340, 17), goal)).toBe(true); // an older server: turns are all it knows
    expect(qualified(talking, goal)).toBe(false);
    const vm = progressView(talking, goal, true);
    expect(vm.detail).toBe("6/6 lượt · nói 34% (cần 35%)");
    expect([vm.done, vm.percent < 100]).toEqual([false, true]);
    expect(missingText(talking, goal)).toBe("Còn thiếu: bạn nói 34% thời gian (cần 35%)");
    expect(earlyEndText("mission", missingText(talking, goal))).toBe(
      "Kết thúc bây giờ thì nhiệm vụ bị tính là bỏ dở hoặc chưa đạt và mất XP. " +
        "Còn thiếu: bạn nói 34% thời gian (cần 35%).",
    );
    const reached = { ...c(340, 17), talk: { ...short, share: 41, reached: true, missing: "" } };
    expect(qualified(reached, goal)).toBe(true);
    expect(progressView(reached, goal, true)).toMatchObject({ detail: "Đã đạt chuẩn", done: true });
    expect(missingText(reached, goal)).toBe("");
  });

  it("asks before ending early; staying is the default", () => {
    const host = document.createElement("div");
    document.body.append(host);
    const onEnd = vi.fn();
    confirmEarlyEnd(host, "còn 1:20", onEnd);
    // talking freely costs no XP: the lesson just does not count as a day of practice yet
    expect(host.textContent).toContain(
      "buổi này chưa được tính là một ngày học (còn 1:20 nữa là đạt).",
    );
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

  it("says what ending early costs: a mission loses XP, an exam also waits", () => {
    expect(earlyEndText("free", "")).toBe(
      "Kết thúc bây giờ thì buổi này chưa được tính là một ngày học.",
    );
    expect(earlyEndText("mission", "còn 2 vòng")).toBe(
      "Kết thúc bây giờ thì nhiệm vụ bị tính là bỏ dở hoặc chưa đạt và mất XP (còn 2 vòng nữa là đạt).",
    );
    expect(earlyEndText("exam", "")).toContain("phải chờ mới thi lại");
    const host = document.createElement("div");
    confirmEarlyEnd(host, "", vi.fn(), "exam");
    expect(host.querySelector("strong")?.textContent).toBe("Bài kiểm tra chưa xong");
    confirmEarlyEnd(host, "", vi.fn(), "mission");
    expect(host.querySelector("strong")?.textContent).toBe("Nhiệm vụ chưa xong");
  });

  it("follows what the lesson's mission asks: its rounds, or its turns", () => {
    expect(goalFor(DEFAULT_GOAL, null)).toBe(DEFAULT_GOAL);
    expect(goalFor(DEFAULT_GOAL, { turns: 0, rounds: 0 })).toBe(DEFAULT_GOAL);
    // a mission played in rounds counts by its rounds only, however long it lasts
    const rounds = goalFor(DEFAULT_GOAL, { turns: 0, rounds: 8 });
    expect(qualified(c(900, 30, 7), rounds)).toBe(false);
    expect(qualified(c(60, 8, 8), rounds)).toBe(true);
    expect(progressView(c(30, 0), rounds, true)).toMatchObject({ detail: "0/8 vòng", percent: 0 });
    expect(progressView(c(90, 4, 4, 30), rounds, true)).toMatchObject({
      detail: "Vòng 4 · 30 điểm",
      percent: 50,
    });
    expect(missingText(c(90, 4, 5), rounds)).toBe("còn 3 vòng");
    expect(missingText(c(90, 8, 8), rounds)).toBe("");
    // a conversation counts by its turns, not by the clock
    const turns = goalFor(DEFAULT_GOAL, { turns: 8, rounds: 0 });
    expect(qualified(c(20, 8), turns)).toBe(true);
    expect(qualified(c(900, 7), turns)).toBe(false);
    expect(progressView(c(40, 2), turns, true)).toMatchObject({
      detail: "2/8 lượt nói",
      percent: 25,
    });
    expect(missingText(c(40, 6), turns)).toBe("còn 2 lượt nói");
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
