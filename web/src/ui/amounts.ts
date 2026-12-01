/**
 * Amounts are shown with an icon after the number, never with the unit's word: credit as a coin,
 * XP as an experience potion. View models keep the words ("1 200 credit", "+40 XP"):
 * `amountText` turns each "<number> credit" / "<number> XP" into the number and its icon when it
 * is rendered. Screen readers still hear the word (visually hidden).
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

/** A number (with thousands spaces, a sign) followed by "credit" or "XP". */
const AMOUNT = /([−+-]?\d[\d   ]*)\s?(credit|XP)\b/g;

/** The coin that stands for the unit; `title` explains it on hover. */
export function coin(size = 16): HTMLElement {
  return el("span", { class: "coin", title: "credit (1 credit = 1 000 đ)" }, [
    lineIcon("coins", size),
    el("span", { class: "sr-only", text: " credit" }),
  ]);
}

/** The experience potion that stands for XP. */
export function xpIcon(size = 16): HTMLElement {
  return el("span", { class: "xp-potion", title: "XP (điểm kinh nghiệm)" }, [
    lineIcon("potion", size),
    el("span", { class: "sr-only", text: " XP" }),
  ]);
}

/** A text with every "<number> credit" / "<number> XP" shown as the number and its icon. */
export function amountText(text: string, size = 16): Node[] {
  const out: Node[] = [];
  let last = 0;
  for (const match of text.matchAll(AMOUNT)) {
    const at = match.index ?? 0;
    if (at > last) out.push(document.createTextNode(text.slice(last, at)));
    const amount = (match[1] ?? "").trimEnd();
    const icon = match[2] === "XP" ? xpIcon(size) : coin(size);
    out.push(el("span", { class: "coin-amount" }, [amount, icon]));
    last = at + match[0].length;
  }
  if (last < text.length) out.push(document.createTextNode(text.slice(last)));
  return out;
}

/** `el` with a text that may carry amounts of credit or XP. */
export function amountEl<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Readonly<Record<string, string>>,
  text: string,
): HTMLElementTagNameMap[K] {
  return el(tag, attrs, amountText(text));
}
