/** Settings of the current learner: edit the profile, export or delete all of their data. */
import type { Profile, ProfileInput } from "../api/schemas";
import { el, replaceChildren } from "../ui/dom";
import { commitField, errorBox, field, goalFields, readProfileForm } from "./profiles";

const GOALS = [5, 10, 15, 20, 30] as const;

export interface Looks {
  readonly avatar: string;
  readonly background: string;
  readonly avatars: readonly { readonly id: string; readonly label: string }[];
  readonly backgrounds: readonly { readonly id: string; readonly label: string }[];
}

export interface SettingsViewModel {
  readonly looks: Looks | null;
  readonly state: "loading" | "error" | "ready";
  readonly profile: Profile | null;
  readonly notice: string;
  readonly error: string | null;
  /** A course runs: it sets the goal and the days a week, which cannot be changed here. */
  readonly courseLocked: boolean;
}

export const COURSE_LOCK_NOTE =
  "Đang có khoá học: mục tiêu và số ngày học mỗi tuần theo khoá học, không đổi được cho đến khi khoá kết thúc.";

export function settingsView(
  profile: Profile | null,
  error: string | null,
  notice = "",
  looks: Looks | null = null,
  courseLocked = false,
): SettingsViewModel {
  return {
    courseLocked,
    looks,
    state: profile ? "ready" : error ? "error" : "loading",
    profile,
    notice,
    error,
  };
}

/** Deleting needs the learner's name typed again (case and spaces do not matter). */
export function canDelete(typed: string, name: string): boolean {
  const norm = (s: string) => s.trim().toLocaleLowerCase("vi");
  return norm(typed) !== "" && norm(typed) === norm(name);
}

export function exportFileName(profile: Profile, now: Date): string {
  const day = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}${String(
    now.getDate(),
  ).padStart(2, "0")}`;
  return `emma-${profile.id.slice(0, 8)}-${day}.json`;
}

export interface SettingsHandlers {
  readonly onSave: (input: ProfileInput) => void;
  readonly onExport: () => void;
  readonly onDelete: () => void;
  readonly onRetry: () => void;
  readonly onLook?: (kind: "avatar" | "background", id: string) => void;
}

function lookSection(looks: Looks, on: SettingsHandlers): HTMLElement {
  const pick = (
    kind: "avatar" | "background",
    choices: Looks["avatars"],
    current: string,
    label: string,
  ) => {
    const select = el(
      "select",
      { "data-testid": `look-${kind}` },
      choices.map((c) => el("option", { value: c.id, text: c.label })),
    );
    select.value = current;
    select.addEventListener("change", () => on.onLook?.(kind, select.value));
    return field(label, select);
  };
  return el("section", { class: "sheet profile-form" }, [
    el("h2", { class: "section-title", text: "Emma và căn phòng" }),
    pick("avatar", looks.avatars, looks.avatar, "Nhân vật (đổi sẽ tải lại trang)"),
    pick("background", looks.backgrounds, looks.background, "Phòng học"),
  ]);
}

/** The goal selects are kept but cannot be changed while a course runs. */
function lockGoal(selects: readonly HTMLSelectElement[], row: HTMLElement): void {
  for (const s of selects) s.disabled = true;
  row.append(
    el("p", { class: "field-hint", "data-testid": "course-lock", text: COURSE_LOCK_NOTE }),
  );
}

/** Without the goal fields: the server refuses them while a course runs. */
export function withoutGoal(input: ProfileInput): ProfileInput {
  const { goalCefr: _g, goalMonths: _m, commitDays: _d, ...rest } = input;
  return rest;
}

function editForm(p: Profile, on: SettingsHandlers, locked = false): HTMLElement {
  const name = el("input", { type: "text", name: "name", maxlength: "40", value: p.name });
  const kind = el("select", { name: "kind" }, [
    el("option", { value: "adult", text: "Người lớn" }),
    el("option", { value: "child", text: "Trẻ em" }),
  ]);
  kind.value = p.kind;
  const occupation = el("input", { type: "text", maxlength: "200", value: p.occupation });
  const interests = el("input", { type: "text", maxlength: "200", value: p.interests });
  const goal = el(
    "select",
    {},
    GOALS.map((g) => el("option", { value: String(g), text: `${g} phút mỗi ngày` })),
  );
  goal.value = String(p.dailyGoalMin);
  const target = goalFields(p.goalCefr, p.goalMonths);
  const commit = commitField(p.commitDays);
  if (locked) lockGoal([target.level, target.months, commit.select], commit.row);
  const audio = el("input", { type: "checkbox", name: "keepAudio" });
  audio.checked = p.keepAudio;
  const problem = el("p", { class: "form-error", role: "alert" });
  problem.hidden = true;
  const form = el("form", { class: "sheet profile-form", "data-testid": "settings-form" }, [
    el("h2", { class: "section-title", text: "Hồ sơ" }),
    field("Tên", name),
    field("Bạn là", kind),
    field("Nghề nghiệp hoặc lớp đang học", occupation),
    field("Sở thích", interests),
    target.row,
    field("Mỗi ngày", goal),
    commit.row,
    el("label", { class: "field check" }, [
      audio,
      el("span", {
        text: "Lưu ghi âm câu nói của tôi trên máy để gỡ lỗi (tự xoá sau 7 ngày)",
      }),
    ]),
    problem,
    el("div", { class: "form-actions" }, [
      el("button", { class: "primary", type: "submit", text: "Lưu thay đổi" }),
    ]),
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
    });
    problem.hidden = result.ok;
    if (!result.ok) {
      problem.textContent = result.message;
      return;
    }
    const input = { ...result.input, keepAudio: audio.checked };
    on.onSave(locked ? withoutGoal(input) : input);
  });
  return form;
}

function dataSection(p: Profile, on: SettingsHandlers): HTMLElement {
  const exportButton = el("button", {
    class: "ghost",
    type: "button",
    "data-testid": "export",
    text: "Tải dữ liệu về (JSON)",
  });
  exportButton.addEventListener("click", on.onExport);
  const confirm = el("input", {
    type: "text",
    "aria-label": `Gõ lại tên ${p.name} để xoá`,
    placeholder: p.name,
    "data-testid": "delete-confirm",
  });
  const remove = el("button", {
    class: "danger",
    type: "button",
    "data-testid": "delete-profile",
    text: "Xoá hồ sơ và toàn bộ dữ liệu",
  });
  remove.disabled = true;
  confirm.addEventListener("input", () => {
    remove.disabled = !canDelete(confirm.value, p.name);
  });
  remove.addEventListener("click", () => {
    if (canDelete(confirm.value, p.name)) on.onDelete();
  });
  return el("section", { class: "sheet danger-zone" }, [
    el("h2", { class: "section-title", text: "Dữ liệu" }),
    el("p", {
      class: "muted",
      text: "Mọi dữ liệu học của bạn chỉ nằm trên máy này. Tải về để lưu trữ hoặc chuyển máy.",
    }),
    exportButton,
    el("p", {
      text: `Xoá hồ sơ sẽ xoá vĩnh viễn lịch sử, điểm, lộ trình và huy hiệu của ${p.name}. Gõ lại tên để xác nhận:`,
    }),
    el("div", { class: "form-actions" }, [confirm, remove]),
  ]);
}

export function renderSettings(
  root: HTMLElement,
  vm: SettingsViewModel,
  on: SettingsHandlers,
): void {
  const children: Node[] = [el("h1", { class: "page-title", text: "Cài đặt" })];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, vm.profile ? null : on.onRetry));
  if (vm.notice) children.push(el("p", { class: "notice", role: "status", text: vm.notice }));
  if (vm.profile) {
    // the long profile form, and beside it (on a wide screen) the look and the data
    const side = [...(vm.looks ? [lookSection(vm.looks, on)] : []), dataSection(vm.profile, on)];
    children.push(
      editForm(vm.profile, on, vm.courseLocked),
      el("div", { class: "settings-side" }, side),
    );
  }
  replaceChildren(root, [el("div", { class: "settings", "data-testid": "settings" }, children)]);
}
