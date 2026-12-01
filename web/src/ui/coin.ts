/**
 * Credit is shown as a coin after the number ("1 200" + coin), never as the word. View models
 * keep the word ("1 200 credit"): `coinText` turns each "<number> credit" into the number and a
 * coin when it is rendered. Screen readers still hear "credit" (a visually hidden word).
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

/** A number (with thousands spaces, a sign) followed by the word "credit". */
const AMOUNT = /([−+-]?\d[\d   ]*)\s?credit\b/g;

/** The coin that stands for the unit; `title` explains it on hover. */
export function coin(size = 16): HTMLElement {
  return el("span", { class: "coin", title: "credit (1 credit = 1 000 đ)" }, [
    lineIcon("coins", size),
    el("span", { class: "sr-only", text: " credit" }),
  ]);
}

/** A text with every "<number> credit" shown as the number and a coin. */
export function coinText(text: string, size = 16): Node[] {
  const out: Node[] = [];
  let last = 0;
  for (const match of text.matchAll(AMOUNT)) {
    const at = match.index ?? 0;
    if (at > last) out.push(document.createTextNode(text.slice(last, at)));
    const amount = (match[1] ?? "").trimEnd();
    out.push(el("span", { class: "coin-amount" }, [amount, coin(size)]));
    last = at + match[0].length;
  }
  if (last < text.length) out.push(document.createTextNode(text.slice(last)));
  return out;
}

/** `el` with a text that may carry credit amounts. */
export function coinEl<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Readonly<Record<string, string>>,
  text: string,
): HTMLElementTagNameMap[K] {
  return el(tag, attrs, coinText(text));
}
