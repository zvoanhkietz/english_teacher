/** What each roadmap level means, in a few plain words (the CEFR codes alone say nothing). */
import type { LineIcon } from "../ui/icons";

export interface LevelInfo {
  readonly code: string;
  readonly name: string;
  readonly meaning: string;
  readonly icon: LineIcon;
  readonly tone: string;
  /** How the learner travels this stretch of the road: bicycle -> scooter -> ... -> plane. */
  readonly vehicle: LineIcon;
  readonly vehicleName: string;
}

export const LEVELS: readonly LevelInfo[] = [
  {
    code: "A1",
    name: "Khởi động",
    meaning: "Chào hỏi, giới thiệu bản thân, hỏi đáp câu ngắn.",
    icon: "sparkles",
    tone: "teal",
    vehicle: "bike",
    vehicleName: "Xe đạp",
  },
  {
    code: "A2",
    name: "Giao tiếp cơ bản",
    meaning: "Kể chuyện hằng ngày, mua sắm, hỏi đường.",
    icon: "chat",
    tone: "sky",
    vehicle: "moped",
    vehicleName: "Xe máy",
  },
  {
    code: "B1",
    name: "Tự tin trò chuyện",
    meaning: "Kể trải nghiệm, nêu ý kiến, xoay xở khi đi du lịch.",
    icon: "trend",
    tone: "violet",
    vehicle: "motorbike",
    vehicleName: "Mô tô",
  },
  {
    code: "B2",
    name: "Lưu loát",
    meaning: "Tranh luận, trình bày ý tưởng, nghe tốc độ thật.",
    icon: "mountain",
    tone: "coral",
    vehicle: "car",
    vehicleName: "Ô tô",
  },
];

export const FINISH: LevelInfo = {
  code: "C1",
  name: "Đích đến",
  meaning: "Nói tự nhiên, linh hoạt như trong công việc thật.",
  icon: "finish",
  tone: "sun",
  vehicle: "plane",
  vehicleName: "Máy bay",
};

export function levelInfo(code: string | null | undefined): LevelInfo | null {
  return LEVELS.find((l) => l.code === code) ?? (code === "C1" || code === "C2" ? FINISH : null);
}
