/**
 * The home page's main button follows what the learner may do live (server learner/access.py,
 * approved 2026-12-03): enrol in a course first, then take the placement test, then chat freely
 * (a few chats a day, each one timed), and buy one more chat when they are used up.
 */
import type { Access } from "../api/schemas";

export type StartAction = "talk" | "enroll" | "placement" | "buy";

export interface StartView {
  readonly action: StartAction;
  readonly label: string;
  /** One line under the greeting; null keeps the usual one. */
  readonly subtitle: string | null;
  /** The placement card and today's missions are shown (they cannot start before). */
  readonly missionsOpen: boolean;
}

/** Less than this left: a chat would end as it begins (server free_talk.MIN_START_S). */
const MIN_START_S = 60;

export function minutes(seconds: number): number {
  return Math.floor(Math.max(0, seconds) / 60);
}

/** `access` null: an older server that knows no such rules (everything as before). */
export function startView(access: Access | null, first: boolean): StartView {
  const usual = first ? "Gặp Emma lần đầu" : "Nói tự do";
  if (access === null) {
    return { action: "talk", label: usual, subtitle: null, missionsOpen: true };
  }
  if (access.stage === "enroll") {
    return {
      action: "enroll",
      label: "Đăng ký khoá học",
      subtitle: "Đăng ký khoá học (dùng credit trong ví) để bắt đầu học trực tiếp với Emma.",
      missionsOpen: false,
    };
  }
  if (access.stage === "placement") {
    return {
      action: "placement",
      label: "Làm bài xếp lớp",
      subtitle: "Làm bài kiểm tra xếp lớp (khoảng 8 phút) để mở nhiệm vụ và tán gẫu với Emma.",
      missionsOpen: false,
    };
  }
  const talk = access.freeTalk;
  if (talk.chatsLeft < 1 || talk.leftS < MIN_START_S) {
    return {
      action: "buy",
      label: `Tán gẫu thêm ${talk.extraChats} lần · ${talk.extraPrice} credit`,
      // why one would pay at all: the free chats of the day are used (2026-12-03)
      subtitle: `Hôm nay bạn đã tán gẫu đủ ${talk.chatsAllowed} lần miễn phí. Nhiệm vụ bên dưới vẫn học bình thường.`,
      missionsOpen: true,
    };
  }
  return {
    action: "talk",
    label: "Tán gẫu với Emma",
    subtitle: `Còn ${talk.chatsLeft}/${talk.chatsAllowed} lần tán gẫu hôm nay, mỗi lần tối đa ${minutes(Math.min(talk.lessonMaxS, talk.leftS))} phút.`,
    missionsOpen: true,
  };
}
