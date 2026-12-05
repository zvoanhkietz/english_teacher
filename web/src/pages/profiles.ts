/** "Who is learning?": pick a learner profile or create one. */

import type { Profile, ProfileInput } from "../api/schemas";
import { account, accountLine } from "../state/account";
import { el, replaceChildren } from "../ui/dom";
import { avatarHue, initial } from "./format";

export const GOAL_CHOICES = [5, 10, 15, 20, 30] as const;
const NAME_MAX = 40;
const TEXT_MAX = 200;

export interface ProfileCard {
  readonly id: string;
  readonly name: string;
  readonly initial: string;
  readonly hue: number;
  readonly subtitle: string;
}

export interface ProfilesView {
  readonly state: "loading" | "error" | "ready";
  readonly title: string;
  readonly cards: readonly ProfileCard[];
  /** With no profile yet the form is the whole screen. */
  readonly showForm: boolean;
  readonly canCancelForm: boolean;
  readonly error: string | null;
}

export function profilesView(
  profiles: readonly Profile[] | null,
  opts: { readonly formOpen: boolean; readonly error: string | null },
): ProfilesView {
  if (profiles === null) {
    return {
      state: opts.error ? "error" : "loading",
      title: "Ai đang học?",
      cards: [],
      showForm: false,
      canCancelForm: false,
      error: opts.error,
    };
  }
  const cards = profiles.map((p) => ({
    id: p.id,
    name: p.name,
    initial: initial(p.name),
    hue: avatarHue(p.name),
    subtitle: [p.kind === "child" ? "Trẻ em" : "Người lớn", p.cefr].filter(Boolean).join(" · "),
  }));
  const first = cards.length === 0;
  return {
    state: "ready",
    title: first ? "Chào bạn! Tạo hồ sơ để bắt đầu" : "Ai đang học?",
    cards,
    showForm: first || opts.formOpen,
    canCancelForm: !first,
    error: opts.error,
  };
}

/** Returns a Vietnamese message when the form cannot be sent, otherwise the cleaned input. */
export function readProfileForm(raw: {
  readonly name: string;
  readonly kind: string;
  readonly occupation: string;
  readonly interests: string;
  readonly goal: string;
  readonly goalCefr?: string;
  readonly goalMonths?: string;
  readonly commitDays?: string;
  /** "" (the placement test decides) or the level they say they are at. */
  readonly startCefr?: string;
  readonly fixedLevel?: boolean;
}): { ok: true; input: ProfileInput } | { ok: false; message: string } {
  const name = raw.name.trim();
  if (!name) return { ok: false, message: "Bạn nhập tên giúp mình nhé." };
  if ([...name].length > NAME_MAX) return { ok: false, message: "Tên dài quá 40 ký tự." };
  const goal = Number(raw.goal);
  return {
    ok: true,
    input: {
      name,
      kind: raw.kind === "child" ? "child" : "adult",
      occupation: raw.occupation.trim().slice(0, TEXT_MAX),
      interests: raw.interests.trim().slice(0, TEXT_MAX),
      dailyGoalMin: GOAL_CHOICES.includes(goal as (typeof GOAL_CHOICES)[number]) ? goal : 10,
      goalCefr: GOAL_LEVELS.some((g) => g.code === raw.goalCefr) ? (raw.goalCefr ?? null) : null,
      goalMonths: GOAL_MONTHS.includes(Number(raw.goalMonths)) ? Number(raw.goalMonths) : 4,
      commitDays: clampCommitDays(Number(raw.commitDays ?? DEFAULT_COMMIT_DAYS)),
      ...startOf(raw.startCefr, raw.fixedLevel === true),
    },
  };
}

/**
 * The level a learner says they are at when the profile is made: no placement test then
 * (2026-12-05: learners who already spoke well were placed at A1 by a test that went wrong).
 * The first lessons settle each skill where it really is, up or down.
 */
export const START_LEVELS = [
  { code: "A1", label: "A1 · Chào hỏi, nói tên tuổi, vài câu đơn giản" },
  { code: "A2", label: "A2 · Nói câu ngắn về bản thân, gia đình, việc hằng ngày" },
  { code: "B1", label: "B1 · Kể chuyện đã qua, nói lý do, trò chuyện chủ đề quen thuộc" },
  { code: "B2", label: "B2 · Nói lưu loát, nêu và bảo vệ ý kiến" },
  { code: "C1", label: "C1 · Diễn đạt tự nhiên, chính xác như người dùng thành thạo" },
] as const;

function startOf(level: string | undefined, fixed: boolean): Partial<ProfileInput> {
  if (!START_LEVELS.some((l) => l.code === level)) return {};
  return fixed ? { startCefr: level, fixedLevel: true } : { startCefr: level };
}

/** "Trình độ hiện tại", and for an admin "Giữ cố định" (to try how Emma teaches at a level). */
function startFields(admin: boolean): {
  row: HTMLElement;
  level: HTMLSelectElement;
  fixed: HTMLInputElement | null;
} {
  const level = el("select", { name: "startCefr", "data-testid": "start-cefr" }, [
    el("option", { value: "", text: "Chưa biết, làm bài xếp lớp" }),
    ...START_LEVELS.map((l) => el("option", { value: l.code, text: l.label })),
  ]);
  const children: Node[] = [
    el("span", { class: "field-label", text: "Trình độ tiếng Anh hiện tại" }),
    level,
    el("span", {
      class: "field-hint",
      text:
        "Chọn mức gần đúng nhất thì không cần làm bài xếp lớp; vài buổi đầu Emma tự chỉnh lại " +
        'cho đúng. Không chắc thì chọn "Chưa biết".',
    }),
  ];
  let fixed: HTMLInputElement | null = null;
  if (admin) {
    fixed = el("input", { type: "checkbox", name: "fixedLevel", "data-testid": "fixed-level" });
    const fixedRow = el("label", { class: "field check" }, [
      fixed,
      el("span", { text: "Giữ cố định trình độ này (admin, để thử)" }),
    ]);
    fixedRow.hidden = true;
    level.addEventListener("change", () => {
      fixedRow.hidden = level.value === "";
    });
    children.push(fixedRow);
  }
  return { row: el("div", { class: "field start-level" }, children), level, fixed };
}

/** Levels a learner can aim for, with what each means. */
export const GOAL_LEVELS = [
  { code: "A2", label: "Fledgling (A2) · Giao tiếp cơ bản" },
  { code: "B1", label: "Flyer (B1) · Tự tin trò chuyện" },
  { code: "B2", label: "Soarer (B2) · Lưu loát" },
  { code: "C1", label: "Legend (C1) · Thành thạo" },
] as const;
export const GOAL_MONTHS = [2, 3, 4, 6, 9, 12];

/** Days a week a learner can commit to (server: learner/effort.py). */
export const COMMIT_DAYS = [3, 4, 5, 6, 7] as const;
export const DEFAULT_COMMIT_DAYS = 5;
export const COMMIT_HINT =
  "Tuần nào học ít hơn số ngày này sẽ mất XP: −40 cho mỗi ngày thiếu và −100 vì không xong nhiệm vụ tuần.";

export function clampCommitDays(days: number): number {
  if (!Number.isFinite(days)) return DEFAULT_COMMIT_DAYS;
  return Math.max(COMMIT_DAYS[0], Math.min(7, Math.round(days)));
}

/** "Số ngày học mỗi tuần": the commitment the weekly quest and its penalty are counted by. */
export function commitField(days: number): { row: HTMLElement; select: HTMLSelectElement } {
  const select = el(
    "select",
    { name: "commitDays", "data-testid": "commit-days" },
    COMMIT_DAYS.map((d) => el("option", { value: String(d), text: `${d} ngày mỗi tuần` })),
  );
  select.value = String(clampCommitDays(days));
  return { row: field("Số ngày học mỗi tuần", select, COMMIT_HINT), select };
}

/** Two selects: "I want to reach [level] in [n months]". */
export function goalFields(
  level: string | null,
  months: number,
): { row: HTMLElement; level: HTMLSelectElement; months: HTMLSelectElement } {
  const levelSelect = el("select", { name: "goalCefr", "aria-label": "Mục tiêu" }, [
    el("option", { value: "", text: "Chưa đặt mục tiêu" }),
    ...GOAL_LEVELS.map((g) => el("option", { value: g.code, text: g.label })),
  ]);
  levelSelect.value = level ?? "";
  const monthSelect = el(
    "select",
    { name: "goalMonths", "aria-label": "Trong bao lâu" },
    GOAL_MONTHS.map((m) => el("option", { value: String(m), text: `trong ${m} tháng` })),
  );
  monthSelect.value = String(GOAL_MONTHS.includes(months) ? months : 4);
  const row = el("div", { class: "field" }, [
    el("span", { class: "field-label", text: "Mình muốn đạt" }),
    el("div", { class: "goal-row" }, [levelSelect, monthSelect]),
    el("span", {
      class: "field-hint",
      text: "Emma sẽ cho biết mỗi tuần cần học bao nhiêu buổi để kịp.",
    }),
  ]);
  return { row, level: levelSelect, months: monthSelect };
}

export interface ProfilesHandlers {
  readonly onPick: (id: string) => void;
  readonly onCreate: (input: ProfileInput) => void;
  readonly onOpenForm: () => void;
  readonly onCancelForm: () => void;
  readonly onRetry: () => void;
}

export function renderProfiles(root: HTMLElement, vm: ProfilesView, on: ProfilesHandlers): void {
  const art = el("img", { class: "profiles-emma", src: "/emma.jpg", alt: "" });
  art.addEventListener("error", () => art.remove());
  const children: Node[] = [art, el("h1", { class: "page-title", text: vm.title })];
  const line = accountParagraph();
  if (line) children.push(line);
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, vm.state === "error" ? on.onRetry : null));
  if (vm.state === "ready" && !vm.showForm) children.push(cardGrid(vm, on));
  if (vm.showForm) children.push(profileForm(vm, on));
  replaceChildren(root, [el("div", { class: "profiles", "data-testid": "profiles" }, children)]);
}

function accountParagraph(): HTMLElement | null {
  const who = accountLine(account());
  return who ? el("p", { class: "account-line", "data-testid": "account-line", text: who }) : null;
}

/** The account became known after the picker was drawn: add its line. */
export function paintAccountLine(root: HTMLElement): void {
  const title = root.querySelector(".profiles .page-title");
  const line = accountParagraph();
  if (!title || !line) return;
  root.querySelector(".profiles .account-line")?.remove();
  title.after(line);
}

function cardGrid(vm: ProfilesView, on: ProfilesHandlers): HTMLElement {
  const cards = vm.cards.map((c) => {
    const face = el("span", { class: "face", "aria-hidden": "true", text: c.initial });
    face.style.setProperty("--hue", String(c.hue));
    const card = el("button", { class: "profile-card", type: "button", "data-profile": c.id }, [
      face,
      el("span", { class: "profile-name", text: c.name }),
      el("span", { class: "muted", text: c.subtitle }),
    ]);
    card.addEventListener("click", () => on.onPick(c.id));
    return card;
  });
  const add = el(
    "button",
    { class: "profile-card add", type: "button", "data-testid": "add-profile" },
    [
      el("span", { class: "face plus", "aria-hidden": "true", text: "+" }),
      el("span", { class: "profile-name", text: "Thêm hồ sơ" }),
    ],
  );
  add.addEventListener("click", on.onOpenForm);
  return el("div", { class: "profile-grid" }, [...cards, add]);
}

export function field(label: string, control: HTMLElement, hint = ""): HTMLElement {
  const children: Node[] = [el("span", { class: "field-label", text: label }), control];
  if (hint) children.push(el("span", { class: "field-hint", text: hint }));
  return el("label", { class: "field" }, children);
}

function profileForm(vm: ProfilesView, on: ProfilesHandlers): HTMLElement {
  const name = el("input", { type: "text", name: "name", maxlength: "40", autocomplete: "off" });
  const kind = el("select", { name: "kind" }, [
    el("option", { value: "adult", text: "Người lớn" }),
    el("option", { value: "child", text: "Trẻ em" }),
  ]);
  const occupation = el("input", { type: "text", name: "occupation", maxlength: "200" });
  const interests = el("input", { type: "text", name: "interests", maxlength: "200" });
  const goal = el(
    "select",
    { name: "goal" },
    GOAL_CHOICES.map((g) => el("option", { value: String(g), text: `${g} phút mỗi ngày` })),
  );
  goal.value = "10";
  const target = goalFields("B1", 4);
  const commit = commitField(DEFAULT_COMMIT_DAYS);
  const start = startFields(account().isAdmin);
  const problem = el("p", { class: "form-error", role: "alert" });
  problem.hidden = true;
  const submit = el("button", { class: "primary", type: "submit", text: "Tạo hồ sơ" });
  const buttons: Node[] = [submit];
  if (vm.canCancelForm) {
    const cancel = el("button", { class: "ghost", type: "button", text: "Huỷ" });
    cancel.addEventListener("click", on.onCancelForm);
    buttons.push(cancel);
  }
  const form = el("form", { class: "sheet profile-form", "data-testid": "profile-form" }, [
    field("Tên của bạn", name),
    field("Bạn là", kind),
    field("Nghề nghiệp hoặc lớp đang học", occupation, "Ví dụ: kỹ sư phần mềm, học sinh lớp 3"),
    field("Sở thích", interests, "Emma sẽ chọn chủ đề theo sở thích của bạn"),
    target.row,
    field("Mỗi ngày", goal),
    commit.row,
    start.row,
    problem,
    el("div", { class: "form-actions" }, buttons),
  ]);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const result = readProfileForm({
      name: name.value,
      kind: kind.value,
      occupation: occupation.value,
      interests: interests.value,
      goal: goal.value,
      goalCefr: target.level.value,
      goalMonths: target.months.value,
      commitDays: commit.select.value,
      startCefr: start.level.value,
      fixedLevel: start.fixed?.checked === true,
    });
    problem.hidden = result.ok;
    if (result.ok) on.onCreate(result.input);
    else problem.textContent = result.message;
  });
  return form;
}

export function errorBox(message: string, onRetry: (() => void) | null): HTMLElement {
  const children: Node[] = [el("span", { text: message })];
  if (onRetry) {
    const retry = el("button", { class: "ghost", type: "button", text: "Thử lại" });
    retry.addEventListener("click", onRetry);
    children.push(retry);
  }
  return el("div", { class: "error-box", role: "alert" }, children);
}
