/** The grade of one lesson: overall, speaking, listening, what went well, what to practise. */
import type { LessonDetail, Metrics, Practised } from "../api/schemas";
import {
  type CompetencyCardView,
  type EvidenceShown,
  lessonRadar,
  lessonRadarView,
  skillChangeList,
} from "../ui/competency";
import { el } from "../ui/dom";
import { type LineIcon, lineIcon } from "../ui/icons";
import { type FetchVoice, speakerButton } from "../ui/speaker";

export type ReportState = "grading" | "skipped" | "failed" | "evaluated";

export interface ScoreBar {
  readonly key: string;
  readonly label: string;
  readonly value: number;
}

export interface ReportView {
  /** Sentences Emma corrected and had the learner say, with how the sounds came out. */
  readonly practice: readonly PracticeRow[];
  readonly state: ReportState;
  readonly overall: number | null;
  readonly speaking: number | null;
  readonly listening: number | null;
  readonly speakingParts: readonly ScoreBar[];
  readonly listeningParts: readonly ScoreBar[];
  readonly summary: string;
  readonly strengths: readonly string[];
  readonly focus: readonly string[];
  readonly newWords: readonly { readonly en: string; readonly vi: string }[];
  readonly measured: readonly string[];
  readonly note: string | null;
  /** Why this lesson scored lower than its parts (little speech, the transcript open). */
  readonly scoreNotes: readonly string[];
  readonly canRegrade: boolean;
  readonly level: string | null;
  /** What this lesson showed about each skill (competency, not points for effort). */
  readonly evidence: readonly EvidenceShown[];
  /** The six skills after this lesson (the same chart as the home page); null: nothing yet. */
  readonly radar: CompetencyCardView | null;
  /** A scored challenge: its score and each round. */
  readonly challenge: {
    readonly score: number;
    readonly passed: boolean;
    readonly rounds: readonly {
      readonly title: string;
      readonly detail: string;
      readonly points: string;
    }[];
  } | null;
}

interface RoundShown {
  kind: string;
  item: string;
  points: number;
  max_points: number;
  meaning_vi: string;
  hints: number;
  solved: boolean;
  percent: number | null;
  said: string;
  checked: string;
}

/** What the examiner said of a round after the lesson (it decides the points). */
const VERDICT_VI: Readonly<Record<string, string>> = {
  right: "giám khảo: đúng",
  partly: "giám khảo: đúng một phần",
  wrong: "giám khảo: chưa đúng",
};

function roundRow(r: RoundShown): { title: string; detail: string; points: string } {
  const row = liveRow(r);
  const verdict = VERDICT_VI[r.checked];
  if (!verdict) return row;
  // a right-or-wrong round: the examiner's word replaces Emma's, not added to it
  const plain = r.kind === "quick" || r.kind === "question";
  const said = verdict.charAt(0).toUpperCase() + verdict.slice(1);
  return { ...row, detail: plain ? said : `${row.detail} · ${verdict}` };
}

function liveRow(r: RoundShown): { title: string; detail: string; points: string } {
  if (r.kind === "shadow")
    return { title: r.item, detail: "Nói theo", points: `${r.percent ?? 0}%` };
  if (r.kind === "vocab") {
    const how = !r.solved ? "chưa đoán ra" : r.hints === 0 ? "đúng ngay" : `${r.hints} gợi ý`;
    return {
      title: r.item,
      detail: [r.meaning_vi, how].filter(Boolean).join(" · "),
      points: `${r.points}/${r.max_points}`,
    };
  }
  if (r.kind === "story") {
    return {
      title: r.said || r.item,
      detail: r.solved ? "Đoạn kể" : "Lạc khỏi câu chuyện",
      points: `${r.points}/${r.max_points}`,
    };
  }
  if (r.kind === "clarify") {
    return {
      title: r.item,
      detail: r.said ? `Bạn hỏi: ${r.said}` : "Chưa hỏi lại",
      points: `${r.points}/${r.max_points}`,
    };
  }
  return {
    title: r.item,
    detail: r.solved ? "Đúng" : "Chưa đúng",
    points: `${r.points}/${r.max_points}`,
  };
}

const LABELS: Readonly<Record<string, string>> = {
  fluency: "Trôi chảy",
  clarity: "Rõ ràng",
  accuracy: "Chính xác",
  range: "Vốn từ",
  interaction: "Tương tác",
  coherence: "Mạch lạc",
  volume: "Lượng nói",
  pronunciation: "Phát âm",
  comprehension: "Hiểu ý",
  reaction: "Phản xạ",
  independence: "Tự lực",
};
const SPEAKING = [
  "fluency",
  "clarity",
  "pronunciation",
  "accuracy",
  "range",
  "interaction",
  "coherence",
  "volume",
];
const LISTENING = ["comprehension", "reaction", "independence"];

const NOTES: Readonly<Record<ReportState, string | null>> = {
  grading: "Emma đang chấm buổi học này, thường mất 10–30 giây…",
  skipped: "Buổi học quá ngắn nên không chấm điểm. Nói ít nhất 5 lượt và hơn 1,5 phút nhé.",
  failed: "Chưa chấm được bằng AI. Điểm dưới đây chỉ tính từ số đo trên máy.",
  evaluated: null,
};

function stateOf(status: string): ReportState {
  if (status === "skipped" || status === "failed" || status === "evaluated") return status;
  return "grading";
}

/** Every part of a lesson's score that was measured, speaking first (for the home page). */
export function allBars(parts: Readonly<Record<string, number>>): ScoreBar[] {
  return bars(parts, [...SPEAKING, ...LISTENING]);
}

function bars(parts: Readonly<Record<string, number>>, keys: readonly string[]): ScoreBar[] {
  return keys
    .filter((key) => parts[key] !== undefined)
    .map((key) => ({ key, label: LABELS[key] ?? key, value: parts[key] ?? 0 }));
}

/** Plain-language numbers measured on this Mac. */
export interface PracticeRow {
  readonly text: string;
  readonly detail: string;
  readonly percent: string;
  readonly tone: "good" | "fair" | "weak";
}

/** At or above: the sentence was said clearly (the server's CLEAR_PERCENT). */
const CLEAR_PERCENT = 85;
const FAIR_PERCENT = 70;

/** "θ→t" -> "/θ/ nghe như /t/"; "t→∅" -> "mất âm /t/"; "∅→ə" -> "thừa âm /ə/". */
export function soundText(weak: string): string {
  const [want = "", got = ""] = weak.split("→");
  if (got === "∅" || got === "") return `mất âm /${want}/`;
  if (want === "∅") return `thừa âm /${got}/`;
  return `/${want}/ nghe như /${got}/`;
}

export function practiceRow(p: Practised): PracticeRow {
  const tries = p.tries > 1 ? `${p.tries} lần nói: ${p.first}% → ${p.last}%` : "1 lần nói";
  const gain = p.tries > 1 && p.last > p.first ? " (đã sửa tốt hơn)" : "";
  const off = p.weak.length > 0 ? ` · còn lệch: ${p.weak.map(soundText).join(", ")}` : "";
  const clear = p.last >= CLEAR_PERCENT && p.weak.length === 0 ? " · rõ" : "";
  return {
    text: p.text,
    detail: `${tries}${gain}${clear}${off}`,
    percent: `${p.last}%`,
    tone: p.last >= CLEAR_PERCENT ? "good" : p.last >= FAIR_PERCENT ? "fair" : "weak",
  };
}

export function measuredFacts(m: Metrics | null): string[] {
  if (m === null) return [];
  const facts = [`${m.learner_turns} lượt nói`, `${m.words} từ`];
  if (m.wpm !== null) facts.push(`${Math.round(m.wpm)} từ/phút`);
  if (m.clarity !== null) facts.push(`nghe rõ ${Math.round(m.clarity * 100)}%`);
  if (m.median_latency_ms !== null) {
    facts.push(`phản xạ ${(m.median_latency_ms / 1000).toFixed(1).replace(".", ",")} giây`);
  }
  if (m.talk_share !== null) facts.push(`bạn nói ${Math.round(m.talk_share * 100)}% thời gian`);
  if (m.pron_percent != null) {
    facts.push(`phát âm đúng ${Math.round(m.pron_percent)}% (${m.pron_sentences ?? 0} câu luyện)`);
  }
  if (m.hints > 0) facts.push(`${m.hints} lần gợi ý`);
  if (m.vi_turns > 0) facts.push(`${m.vi_turns} lượt tiếng Việt`);
  return facts;
}

export function reportView(detail: LessonDetail): ReportView {
  const state = stateOf(detail.lesson.status);
  const scores = detail.report?.scores ?? null;
  const ai = detail.report?.ai ?? null;
  const parts = scores?.parts ?? {};
  return {
    state,
    overall: scores?.overall ?? null,
    speaking: scores?.speaking ?? null,
    listening: scores?.listening ?? null,
    speakingParts: bars(parts, SPEAKING),
    listeningParts: bars(parts, LISTENING),
    summary: ai?.summary_vi ?? "",
    strengths: ai?.strengths_vi ?? [],
    focus: ai?.focus_vi ?? [],
    newWords: ai?.new_words ?? [],
    measured: measuredFacts(detail.metrics),
    note: NOTES[state],
    scoreNotes: scores?.notes ?? [],
    canRegrade: state === "failed" || state === "grading",
    level: ai?.cefr || null,
    evidence: detail.evidence,
    radar: lessonRadarView(detail.competency ?? null, detail.evidence),
    practice: (detail.pronunciation ?? []).map(practiceRow),
    challenge: detail.report?.challenge
      ? {
          score: detail.report.challenge.score,
          passed: detail.report.challenge.passed,
          rounds: detail.report.challenge.items.map(roundRow),
        }
      : null,
  };
}

/** A labelled 0..100 bar that screen readers announce as a progress bar. */
export function meter(label: string, value: number, big = false): HTMLElement {
  const clamped = Math.max(0, Math.min(100, Math.round(value)));
  const fill = el("span", { class: "meter-fill" });
  fill.style.width = `${clamped}%`;
  return el("div", { class: big ? "meter big" : "meter" }, [
    el("span", { class: "meter-label", text: label }),
    el(
      "span",
      {
        class: "meter-track",
        role: "progressbar",
        "aria-label": label,
        "aria-valuemin": "0",
        "aria-valuemax": "100",
        "aria-valuenow": String(clamped),
      },
      [fill],
    ),
    el("span", { class: "meter-value", text: String(clamped) }),
  ]);
}

function list(
  title: string,
  items: readonly string[],
  kind: string,
  icon: LineIcon,
): HTMLElement | null {
  if (items.length === 0) return null;
  return el("div", { class: `report-list ${kind}` }, [
    el("h3", {}, [el("span", { class: `icon-badge ${kind}` }, [lineIcon(icon, 16)]), title]),
    el(
      "ul",
      {},
      items.map((item) => el("li", { text: item })),
    ),
  ]);
}

function scoreGroup(title: string, value: number | null, parts: readonly ScoreBar[]): HTMLElement {
  const details = el("details", { class: "score-group" }, [
    el("summary", {}, [meter(title, value ?? 0, true)]),
    el(
      "div",
      { class: "score-parts" },
      parts.map((p) => meter(p.label, p.value)),
    ),
  ]);
  return details;
}

/** The sentences Emma had the learner say, with how their sounds came out, and a speaker
 * on each that reads it the right way (the sounds alone, as symbols, say little to most). */
function practiceBox(rows: readonly PracticeRow[], voice?: FetchVoice): HTMLElement {
  return el("section", { class: "challenge-box practice-box", "data-testid": "practice" }, [
    el("div", { class: "challenge-top" }, [
      el("span", { class: "icon-badge violet" }, [lineIcon("audio", 18)]),
      el("span", { text: "Luyện phát âm: câu Emma sửa và bạn nói lại" }),
    ]),
    el(
      "ul",
      { class: "round-list" },
      rows.map((r) =>
        el("li", {}, [
          el("strong", { class: "practice-said" }, [
            ...(voice ? [speakerButton(r.text, voice)] : []),
            el("span", { text: r.text }),
          ]),
          el("span", { class: "muted", text: r.detail }),
          el("span", { class: `pts ${r.tone}`, text: r.percent }),
        ]),
      ),
    ),
  ]);
}

function challengeBox(c: NonNullable<ReportView["challenge"]>): HTMLElement {
  return el("section", { class: "challenge-box", "data-testid": "challenge" }, [
    el("div", { class: "challenge-top" }, [
      el("span", { class: `icon-badge ${c.passed ? "teal" : "coral"}` }, [
        lineIcon(c.passed ? "trophy" : "target", 18),
      ]),
      el("strong", { text: String(c.score) }),
      el("span", { text: c.passed ? "Đạt thử thách" : "Chưa đạt thử thách" }),
    ]),
    el(
      "ul",
      { class: "round-list" },
      c.rounds.map((r) =>
        el("li", {}, [
          el("strong", { text: r.title }),
          el("span", { class: "muted", text: r.detail }),
          el("span", { class: "pts", text: r.points }),
        ]),
      ),
    ),
  ]);
}

function highlight(title: string, text: string, tone: string, icon: LineIcon): HTMLElement | null {
  if (!text) return null;
  return el("div", { class: `highlight ${tone}` }, [
    el("span", { class: `icon-badge ${tone}` }, [lineIcon(icon, 18)]),
    el("div", {}, [el("strong", { text: title }), el("p", { text })]),
  ]);
}

/** `voice`: Emma's English voice for the speakers on the practised sentences. */
export function renderReport(
  vm: ReportView,
  onRegrade: () => void,
  voice?: FetchVoice,
): HTMLElement {
  const children: Node[] = [];
  if (vm.overall !== null) {
    const ring = el("div", { class: "score-ring big", "aria-label": `Tổng điểm ${vm.overall}` }, [
      el("span", { class: "overall-value", text: String(vm.overall) }),
      el("span", { class: "overall-label", text: "điểm" }),
    ]);
    ring.style.setProperty("--p", String(vm.overall));
    const head: Node[] = [ring];
    if (vm.radar) {
      head.push(
        el("figure", { class: "lesson-radar" }, [
          lessonRadar(vm.radar),
          el("figcaption", {
            class: "muted",
            text: "Năng lực sau buổi này; nét đứt là trước buổi.",
          }),
        ]),
      );
    }
    children.push(el("div", { class: "report-head" }, head));
    if (vm.scoreNotes.length > 0) {
      children.push(
        el(
          "ul",
          { class: "score-notes", "data-testid": "score-notes" },
          vm.scoreNotes.map((n) => el("li", {}, [lineIcon("info", 16), el("span", { text: n })])),
        ),
      );
    }
  }
  if (vm.state === "grading") {
    children.push(el("div", { class: "skeleton", "aria-hidden": "true" }));
  }
  if (vm.note) children.push(el("p", { class: "muted report-note", text: vm.note }));
  if (vm.canRegrade) {
    const again = el("button", { class: "ghost", type: "button", "data-testid": "regrade" }, [
      lineIcon("refresh", 16),
      el("span", { text: vm.state === "failed" ? "Chấm lại" : "Chấm ngay" }),
    ]);
    again.addEventListener("click", () => {
      again.disabled = true;
      onRegrade();
    });
    children.push(again);
  }
  if (vm.challenge) children.push(challengeBox(vm.challenge));
  if (vm.practice.length > 0) children.push(practiceBox(vm.practice, voice));
  const changes = skillChangeList(vm.evidence);
  if (changes) children.push(changes);
  // at a glance: one line each; everything else waits behind "Xem nhận xét chi tiết"
  const glance = [
    highlight("Điểm mạnh", vm.strengths[0] ?? "", "teal", "sparkles"),
    highlight("Cần luyện", vm.focus[0] ?? "", "coral", "target"),
    highlight(
      "Từ mới",
      vm.newWords.length > 0
        ? `${vm.newWords.length} từ: ${vm.newWords.map((w) => w.en).join(", ")}`
        : "",
      "violet",
      "book",
    ),
  ].filter((x): x is HTMLElement => x !== null);
  if (glance.length > 0) children.push(el("div", { class: "highlights" }, glance));
  const more: Node[] = [];
  if (vm.overall !== null) {
    more.push(
      el("div", { class: "score-groups" }, [
        scoreGroup("Nói", vm.speaking, vm.speakingParts),
        scoreGroup("Nghe", vm.listening, vm.listeningParts),
      ]),
    );
  }
  if (vm.summary) more.push(el("p", { class: "report-summary", text: vm.summary }));
  const lists = [
    list("Điểm mạnh", vm.strengths, "teal", "sparkles"),
    list("Cần luyện", vm.focus, "coral", "target"),
    list(
      "Từ mới",
      vm.newWords.map((w) => (w.vi ? `${w.en} — ${w.vi}` : w.en)),
      "violet",
      "book",
    ),
  ].filter((x): x is HTMLElement => x !== null);
  if (lists.length > 0) more.push(el("div", { class: "report-lists" }, lists));
  if (vm.measured.length > 0) {
    more.push(el("p", { class: "muted report-measured", text: vm.measured.join(" · ") }));
  }
  if (more.length > 0) {
    children.push(
      el("details", { class: "report-more" }, [
        el("summary", {}, [lineIcon("chevron", 16), el("span", { text: "Xem nhận xét chi tiết" })]),
        ...more,
      ]),
    );
  }
  return el("section", { class: "sheet report", "data-testid": "report" }, [
    el("header", { class: "card-head" }, [
      el("span", { class: "icon-badge sun" }, [lineIcon("trophy", 18)]),
      el("h2", { class: "section-title", text: "Kết quả buổi học" }),
    ]),
    ...children,
  ]);
}
