/** "Xem thêm": one button under a list that asks for the next, older items. */
import { el } from "./dom";
import { lineIcon } from "./icons";

export function loadMoreButton(onMore: () => void, label = "Xem thêm"): HTMLButtonElement {
  const button = el("button", { class: "ghost load-more", type: "button" }, [
    el("span", { text: label }),
    lineIcon("chevron", 16),
  ]);
  button.dataset.testid = "load-more";
  button.addEventListener("click", () => {
    button.disabled = true; // one press, one request: the page is drawn again with more
    onMore();
  });
  return button;
}
