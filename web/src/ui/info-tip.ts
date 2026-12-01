/**
 * A small ⓘ button that opens a short explanation next to it. Escape, a second tap or a tap
 * elsewhere closes it; only one is open at a time.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

let openTip: { close: () => void } | null = null;

export function infoTip(label: string, lines: readonly string[]): HTMLElement {
  const panel = el(
    "div",
    { class: "info-pop", role: "dialog", "aria-label": label },
    lines.map((line) => el("p", { text: line })),
  );
  panel.hidden = true;
  const button = el(
    "button",
    {
      class: "info-btn",
      type: "button",
      "aria-label": label,
      "aria-expanded": "false",
      title: label,
    },
    [lineIcon("info", 16)],
  );
  const onKey = (event: KeyboardEvent): void => {
    if (event.key === "Escape") close();
  };
  const onOutside = (event: Event): void => {
    if (!wrap.contains(event.target as Node)) close();
  };
  const close = (): void => {
    panel.hidden = true;
    button.setAttribute("aria-expanded", "false");
    document.removeEventListener("keydown", onKey);
    document.removeEventListener("pointerdown", onOutside);
    if (openTip?.close === close) openTip = null;
  };
  const open = (): void => {
    openTip?.close();
    panel.hidden = false;
    button.setAttribute("aria-expanded", "true");
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onOutside);
    openTip = { close };
  };
  button.addEventListener("click", (event) => {
    event.stopPropagation();
    if (panel.hidden) open();
    else close();
  });
  const wrap = el("span", { class: "info-tip" }, [button, panel]);
  return wrap;
}

/** The words for how far a learner is, one meaning each (ui/dragon.ts). */
export const TERMS: readonly string[] = [
  "Rồng của bạn = trình độ chung: Hatchling (A1) → Fledgling (A2) → Flyer (B1) → Soarer (B2) → Legend (C1).",
  "Lv 1–10 = bạn đã luyện bao nhiêu ở giai đoạn này (thanh XP).",
  "Thanh XP đầy và cả sáu kỹ năng đủ ngưỡng thì mở bài thi: đạt là rồng lớn thêm một giai đoạn.",
  "Mỗi kỹ năng có mã riêng (A1…C1): nó cho biết riêng kỹ năng đó tới đâu.",
];
