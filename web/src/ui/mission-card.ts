/** A small card above the avatar during a lesson with a mission: what today's lesson is for. */
import { el } from "./dom";
import { lineIcon, missionLook } from "./icons";

export interface LessonMission {
  readonly id: string;
  readonly type: string;
  readonly titleVi: string;
  readonly goalVi: string;
  /** An exam: the chat stays closed and there are no hints from the first moment. */
  readonly exam?: boolean;
}

export interface MissionCardElements {
  readonly missionCard: HTMLElement;
  readonly missionIcon: HTMLElement;
  readonly missionTitle: HTMLElement;
  readonly missionGoal: HTMLElement;
  readonly missionClose: HTMLButtonElement;
}

export const MISSION_TYPE_VI: Readonly<Record<string, string>> = {
  free_talk: "Trò chuyện",
  role_play: "Đóng vai",
  listen_story: "Nghe kể chuyện",
  shadowing: "Nói theo",
  vocab_guess: "Đoán từ",
  quick_fire: "Phản xạ nhanh",
  story_build: "Kể theo tranh",
  clarify: "Hỏi lại cho rõ",
};

/**
 * Kinds of mission that are played through the camera (show something, act something out): the
 * camera turns on by itself for them. None of today's missions is one; a new kind that needs
 * the camera is added here.
 */
export const CAMERA_MISSION_TYPES: ReadonlySet<string> = new Set<string>();

export function needsCamera(mission: { readonly type: string } | null): boolean {
  return mission !== null && CAMERA_MISSION_TYPES.has(mission.type);
}

export interface MissionCardView {
  readonly hidden: boolean;
  readonly type: string;
  readonly title: string;
  readonly goal: string;
}

export function missionCardView(
  mission: LessonMission | null,
  lessonActive: boolean,
  dismissed: boolean,
): MissionCardView {
  if (mission === null || !lessonActive || dismissed) {
    return { hidden: true, type: "", title: "", goal: "" };
  }
  const kind = MISSION_TYPE_VI[mission.type] ?? "Nhiệm vụ";
  return {
    hidden: false,
    type: mission.type,
    // an exam's title already says what it is ("Kiểm tra lên B1: Phát âm")
    title: mission.exam ? mission.titleVi : `${kind}: ${mission.titleVi}`,
    goal: mission.goalVi,
  };
}

export function buildMissionCard(): MissionCardElements {
  const missionIcon = el("span", { class: "mission-icon" });
  const missionTitle = el("strong", { class: "mission-title" });
  const missionGoal = el("span", { class: "mission-goal" });
  const missionClose = el("button", {
    class: "mission-close",
    type: "button",
    "aria-label": "Ẩn nhiệm vụ",
    text: "×",
  });
  const missionCard = el("div", { class: "mission-card", "data-testid": "mission-card" }, [
    missionIcon,
    el("div", { class: "mission-text" }, [missionTitle, missionGoal]),
    missionClose,
  ]);
  missionCard.hidden = true;
  return { missionCard, missionIcon, missionTitle, missionGoal, missionClose };
}

export function renderMissionCard(ui: MissionCardElements, vm: MissionCardView): void {
  ui.missionCard.hidden = vm.hidden;
  if (ui.missionTitle.textContent !== vm.title) ui.missionTitle.textContent = vm.title;
  if (ui.missionGoal.textContent !== vm.goal) ui.missionGoal.textContent = vm.goal;
  ui.missionGoal.hidden = vm.goal === "";
  if (ui.missionIcon.dataset.type !== vm.type) {
    const look = missionLook(vm.type);
    ui.missionIcon.dataset.type = vm.type;
    ui.missionIcon.className = `mission-icon icon-badge ${look.tone}`;
    ui.missionIcon.replaceChildren(lineIcon(look.icon, 18));
  }
}
