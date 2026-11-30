/** One finished lesson: its grade, what was said and what Emma corrected. */
import type { Badge, LedgerEntry, LessonDetail } from "../api/schemas";
import type { Caption, CorrectionCard } from "../state/store";
import { renderCaptions, renderCorrections } from "../ui/captions";
import { el, replaceChildren } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { ledgerList, ledgerTotal, signed } from "../ui/xp";
import { badgeMedal } from "./badges";
import { dateText, durationText } from "./format";
import { errorBox } from "./profiles";
import { type ReportView, renderReport, reportView } from "./report";

export interface LessonDetailView {
  readonly state: "loading" | "error" | "ready";
  readonly title: string;
  readonly meta: string;
  readonly recap: string;
  readonly captions: readonly Caption[];
  readonly corrections: readonly CorrectionCard[];
  readonly emptyText: string | null;
  readonly error: string | null;
  readonly report: ReportView | null;
  readonly xp: readonly LedgerEntry[];
  readonly newBadges: readonly Badge[];
  /** The lesson's mission and how it went. */
  readonly mission: {
    readonly title: string;
    readonly result: string;
    readonly done: boolean;
  } | null;
}

const MISSION_RESULT: Readonly<Record<string, string>> = {
  done: "Đạt",
  failed: "Chưa đạt — thử lại lần sau nhé",
  active: "Đang chấm…",
  suggested: "Buổi quá ngắn để đánh giá",
};

export function lessonDetailView(
  detail: LessonDetail | null,
  now: Date,
  error: string | null,
): LessonDetailView {
  if (detail === null) {
    return {
      state: error ? "error" : "loading",
      title: "Buổi học",
      meta: "",
      recap: "",
      captions: [],
      corrections: [],
      emptyText: null,
      error,
      report: null,
      mission: null,
      xp: [],
      newBadges: [],
    };
  }
  const { lesson, turns, mistakes } = detail;
  const meta = [
    durationText(lesson.durationS),
    `${lesson.learnerTurns} lượt nói`,
    lesson.cefr ? `Trình độ ${lesson.cefr}` : "",
  ];
  return {
    state: "ready",
    title: `Buổi học ${dateText(lesson.startedAt, now)}`,
    meta: meta.filter(Boolean).join(" · "),
    recap: lesson.recap,
    captions: turns.map((t) => ({ id: `h-${t.seq}`, who: t.who, lang: t.lang, text: t.text })),
    corrections: mistakes.map((m, i) => ({ id: i + 1, ...m })),
    emptyText: turns.length === 0 ? "Buổi này chưa có lời thoại nào được lưu." : null,
    error,
    report: reportView(detail),
    xp: detail.xp,
    newBadges: detail.badges,
    mission: detail.mission
      ? {
          title: detail.mission.titleVi,
          result: MISSION_RESULT[detail.mission.status] ?? "",
          done: detail.mission.status === "done",
        }
      : null,
  };
}

export interface LessonDetailHandlers {
  readonly onBack: () => void;
  readonly onStart: () => void;
  readonly onRetry: () => void;
  readonly onRegrade: () => void;
  readonly onHome: () => void;
}

export function renderLessonDetail(
  root: HTMLElement,
  vm: LessonDetailView,
  on: LessonDetailHandlers,
): void {
  const back = el("button", { class: "ghost", type: "button", text: "← Lịch sử" });
  back.addEventListener("click", on.onBack);
  const children: Node[] = [back, el("h1", { class: "page-title", text: vm.title })];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.state === "ready") {
    children.push(el("p", { class: "muted", text: vm.meta }));
    if (vm.mission) children.push(missionBlock(vm.mission, on.onHome));
    if (vm.report) children.push(renderReport(vm.report, on.onRegrade));
    if (vm.xp.length > 0 || vm.newBadges.length > 0) children.push(xpBlock(vm));
    if (vm.recap) {
      children.push(
        el("section", { class: "sheet recap" }, [
          el("img", { class: "recap-face", src: "/emma.jpg", alt: "" }),
          el("p", { lang: "en", text: vm.recap }),
        ]),
      );
    }
    const again = el("button", { class: "primary", type: "button" }, [
      lineIcon("mic", 18),
      el("span", { text: "Học tiếp với Emma" }),
    ]);
    again.addEventListener("click", on.onStart);
    children.push(again);
    if (vm.corrections.length > 0) {
      const fixes = el("div", { class: "corrections detail-fixes" });
      renderCorrections(fixes, vm.corrections);
      children.push(
        el("details", { class: "sheet fold" }, [
          el("summary", {}, [
            el("span", { class: "icon-badge coral" }, [lineIcon("target", 18)]),
            el("span", { class: "section-title", text: `Lỗi cần nhớ (${vm.corrections.length})` }),
            lineIcon("chevron", 18),
          ]),
          fixes,
        ]),
      );
    }
    const talk = el("div", { class: "captions detail-captions", "data-testid": "transcript" });
    if (vm.emptyText) talk.append(el("p", { class: "muted", text: vm.emptyText }));
    else renderCaptions(talk, vm.captions);
    const transcript = el("details", { class: "sheet transcript fold" }, [
      el("summary", {}, [
        el("span", { class: "icon-badge sky" }, [lineIcon("chat", 18)]),
        el("span", { class: "section-title", text: "Lời thoại" }),
        lineIcon("chevron", 18),
      ]),
      talk,
    ]);
    children.push(transcript);
  }
  replaceChildren(root, [
    el("div", { class: "lesson-detail", "data-testid": "lesson-detail" }, children),
  ]);
}

function missionBlock(mission: NonNullable<LessonDetailView["mission"]>, onHome: () => void) {
  const next = el("button", { class: "ghost", type: "button", text: "Chủ đề tiếp theo" });
  next.addEventListener("click", onHome);
  return el("section", { class: "sheet mission-result", "data-testid": "mission-result" }, [
    el("span", { class: mission.done ? "mission-badge done" : "mission-badge" }, [
      lineIcon(mission.done ? "check" : "target", 22),
    ]),
    el("div", {}, [
      el("strong", { text: `Nhiệm vụ: ${mission.title}` }),
      el("p", { class: "muted", text: mission.result }),
    ]),
    next,
  ]);
}

function xpBlock(vm: LessonDetailView): HTMLElement {
  const children: Node[] = [
    el("header", { class: "card-head" }, [
      el("span", { class: "icon-badge sun" }, [lineIcon("zap", 18)]),
      el("h2", {
        class: "section-title",
        text: `Điểm kinh nghiệm: ${signed(ledgerTotal(vm.xp))} XP`,
      }),
    ]),
  ];
  if (vm.xp.length > 0) children.push(ledgerList(vm.xp));
  if (vm.newBadges.length > 0) {
    children.push(
      el(
        "div",
        { class: "new-badges", "data-testid": "new-badges" },
        vm.newBadges.map((b) =>
          el("div", { class: "badge-tile earned" }, [
            badgeMedal(b.id),
            el("strong", { text: b.titleVi }),
            el("span", { class: "muted", text: b.descriptionVi }),
          ]),
        ),
      ),
    );
  }
  return el("section", { class: "sheet lesson-xp", "data-testid": "lesson-xp" }, children);
}
