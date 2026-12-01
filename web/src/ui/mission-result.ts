/**
 * How the lesson's mission went, on the report: passed, passed with distinction, failed or
 * given up, with the reason the server judged it by (server: learner/criteria.py `judge`).
 */

import type { LessonDetail } from "../api/schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { lineIcon } from "./icons";
import { MISSION_TYPE_VI } from "./mission-card";

export type Verdict = "excellent" | "passed" | "failed" | "abandoned" | "pending" | "unjudged";

export interface MissionResultView {
  readonly title: string;
  readonly verdict: Verdict;
  readonly verdictText: string;
  readonly why: string;
  /** "72 điểm · cần 65" for a scored challenge; empty for a conversation. */
  readonly scoreText: string;
  readonly reducedText: string;
  readonly done: boolean;
}

/** Missions whose score and pass mark are on the same 0..100 scale (server: SCORED). */
const SCORED = new Set([
  "shadowing",
  "listen_story",
  "quick_fire",
  "vocab_guess",
  "story_build",
  "clarify",
]);

const VERDICT_TEXT: Readonly<Record<Verdict, string>> = {
  excellent: "ĐẠT XUẤT SẮC",
  passed: "ĐẠT",
  failed: "CHƯA ĐẠT",
  abandoned: "BỎ DỞ",
  pending: "Đang chấm…",
  unjudged: "Chưa đánh giá",
};

/** From the mission's status alone: lessons graded before missions were judged, or not yet. */
const BY_STATUS: Readonly<Record<string, Verdict>> = {
  done: "passed",
  failed: "failed",
  active: "pending",
  suggested: "unjudged",
};

const FALLBACK_WHY: Readonly<Record<Verdict, string>> = {
  excellent: "",
  passed: "",
  failed: "Thử lại lần sau nhé.",
  abandoned: "Nhiệm vụ dừng giữa chừng nên bị trừ XP. Bạn có thể làm lại.",
  pending: "",
  unjudged: "Buổi quá ngắn để đánh giá.",
};

function verdictOf(detail: LessonDetail): Verdict {
  const judged = detail.report?.mission ?? null;
  if (judged === null) return BY_STATUS[detail.mission?.status ?? ""] ?? "unjudged";
  if (judged.abandoned) return "abandoned";
  if (!judged.passed) return "failed";
  return judged.excellent ? "excellent" : "passed";
}

/** How an exam is named and what its verdicts are called. */
const PLACEMENT_TEXT: Readonly<Partial<Record<Verdict, string>>> = {
  excellent: "ĐÃ XONG",
  passed: "ĐÃ XONG",
  failed: "CHƯA XONG",
};
const RETRY_NOTE = "Bài kiểm tra này mở lại sau 3 ngày.";
const FINAL_RETRY_NOTE =
  "Nếu còn lượt, bài thi cuối khoá mở lại sau 3 ngày (thi lại mất 10% học phí). Hết lượt thì khoá học được tất toán.";
const BREAKTHROUGH_RETRY_NOTE =
  "Mất 30% thanh XP. Lấp đầy thanh lại, sau 3 ngày bài thi lên giai đoạn mới mở lại.";
const BREAKTHROUGH_PASSED_NOTE =
  "Rồng của bạn đã lớn thêm một giai đoạn: cả sáu kỹ năng mở trình độ mới, thanh XP mới bắt đầu với 400 XP.";
const PLACEMENT_AGAIN = "Bài xếp lớp vẫn mở: bạn làm lại được bất cứ lúc nào.";

function titleOf(kind: string, type: string, titleVi: string): string {
  if (kind === "placement") return "Bài xếp lớp";
  if (kind === "checkpoint") return `Bài kiểm tra: ${titleVi}`;
  if (kind === "final") return "Thi cuối khoá";
  if (kind === "breakthrough") return titleVi || "Thi lên giai đoạn mới";
  return `${MISSION_TYPE_VI[type] ?? "Nhiệm vụ"}: ${titleVi}`;
}

/** What comes next after an exam that was not passed ("" for ordinary missions). */
function nextStep(kind: string, verdict: Verdict, status: string): string {
  if (kind === "checkpoint" && status === "failed") return RETRY_NOTE;
  if (kind === "final" && status === "failed") return FINAL_RETRY_NOTE;
  if (kind === "breakthrough" && status === "failed") return BREAKTHROUGH_RETRY_NOTE;
  if (kind === "breakthrough" && verdict === "passed") return BREAKTHROUGH_PASSED_NOTE;
  if (kind === "placement" && (verdict === "failed" || verdict === "abandoned")) {
    return PLACEMENT_AGAIN;
  }
  return "";
}

export function missionResultView(detail: LessonDetail): MissionResultView | null {
  const mission = detail.mission;
  if (mission === null) return null;
  const judged = detail.report?.mission ?? null;
  const verdict = verdictOf(detail);
  const kind = judged?.kind || mission.kind;
  const scored = judged !== null && (judged.scored ?? SCORED.has(judged.type || mission.type));
  const why = judged?.why_vi || FALLBACK_WHY[verdict];
  return {
    title: titleOf(kind, mission.type, mission.titleVi),
    verdict,
    verdictText: (kind === "placement" && PLACEMENT_TEXT[verdict]) || VERDICT_TEXT[verdict],
    why: [why, nextStep(kind, verdict, mission.status)].filter(Boolean).join(" "),
    scoreText:
      judged && scored && judged.threshold > 0
        ? `${judged.score} điểm · cần ${judged.threshold}`
        : "",
    reducedText: judged?.reduced ? "Có mở khung chat: chỉ được nửa XP" : "",
    done: verdict === "passed" || verdict === "excellent",
  };
}

export function missionResultBlock(vm: MissionResultView, onHome: () => void): HTMLElement {
  const next = el("button", { class: "ghost", type: "button", text: "Nhiệm vụ tiếp theo" });
  next.addEventListener("click", onHome);
  const lines: Node[] = [
    el("span", {
      class: `mission-verdict ${vm.verdict}`,
      "data-testid": "mission-verdict",
      text: vm.verdictText,
    }),
    el("strong", { text: vm.title }),
  ];
  if (vm.why) lines.push(amountEl("p", { class: "muted" }, vm.why));
  if (vm.scoreText) lines.push(el("p", { class: "mission-score", text: vm.scoreText }));
  if (vm.reducedText) lines.push(el("p", { class: "mission-reduced", text: vm.reducedText }));
  return el(
    "section",
    { class: `sheet mission-result ${vm.verdict}`, "data-testid": "mission-result" },
    [
      el("span", { class: vm.done ? "mission-badge done" : "mission-badge" }, [
        lineIcon(vm.done ? "check" : "target", 22),
      ]),
      el("div", { class: "mission-lines" }, lines),
      next,
    ],
  );
}
