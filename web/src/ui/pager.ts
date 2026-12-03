/**
 * "‹ Trước · Trang 2/5 · 21–40 / 83 · Sau ›" under a table whose rows do not fit on one page.
 * Nothing when everything fits.
 */
import { el } from "./dom";

export interface PagerState {
  readonly page: number; // 1-based
  readonly pages: number;
  readonly total: number;
  readonly from: number;
  readonly to: number;
}

export function pager(
  state: PagerState,
  onPage: (page: number) => void,
  testid = "pager",
): HTMLElement | null {
  if (state.pages <= 1) return null;
  const step = (label: string, to: number, rel: string): HTMLButtonElement => {
    const b = el("button", {
      class: "ghost small",
      type: "button",
      rel,
      "aria-label": `${label} (trang ${to})`,
      text: rel === "prev" ? `‹ ${label}` : `${label} ›`,
    });
    b.disabled = to < 1 || to > state.pages;
    b.addEventListener("click", () => onPage(to));
    return b;
  };
  return el("nav", { class: "pager", "aria-label": "Phân trang", "data-testid": testid }, [
    step("Trước", state.page - 1, "prev"),
    el("span", { class: "pager-at", "aria-live": "polite" }, [
      el("strong", { text: `Trang ${state.page}/${state.pages}` }),
      el("span", { class: "muted", text: ` · ${state.from}–${state.to} / ${state.total}` }),
    ]),
    step("Sau", state.page + 1, "next"),
  ]);
}
