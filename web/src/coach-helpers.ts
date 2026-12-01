/** Small helpers of the coach that need none of its state (pure, or one browser call). */
import type { Checkin, Mission } from "./api/schemas";
import { isExamKind } from "./ui/exams";
import type { LessonMission } from "./ui/mission-card";
import { ledgerTotal, signed } from "./ui/xp";

/** What to tell the learner when opening the app closed a week that fell short. */
export function checkinMessage(result: Omit<Checkin, "declining">): string | null {
  if (result.changes.length === 0) return null;
  const lost = ledgerTotal(result.changes);
  const days = result.changes.find((c) => c.reason === "missed_days")?.detail ?? "";
  const what = days
    ? `Tuần trước bạn học thiếu ${days} ngày so với cam kết`
    : "Tuần trước bạn chưa xong nhiệm vụ tuần";
  const xp = lost === 0 ? "XP đã ở mốc giữ nên không bị trừ thêm" : `${signed(lost)} XP`;
  return `${what}: ${xp}. Tuần này làm đủ nhiệm vụ để lấy lại nhé!`;
}

/** Let the browser save a text file (the export). */
export function saveTextFile(name: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

/** What the call screen needs to know about a mission. */
export function lessonMission(m: Mission): LessonMission {
  if (isExamKind(m.kind)) {
    return {
      id: m.id,
      type: m.type,
      titleVi: m.titleVi,
      goalVi: "Bài kiểm tra: khung chat đóng, không có gợi ý",
      exam: true,
    };
  }
  return {
    id: m.id,
    type: m.type,
    titleVi: m.titleVi,
    goalVi: m.skillTitleVi ? `Mục tiêu: ${m.skillTitleVi}` : m.whyVi,
  };
}
