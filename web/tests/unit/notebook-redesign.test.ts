import { describe, expect, it, vi } from "vitest";
import { agoText, notebookView, renderNotebook } from "../../src/pages/notebook";

const NOW = Date.parse("2026-12-04T10:00:00+07:00");
const book = {
  mistakes: [
    {
      kind: "grammar",
      said: "I go",
      better: "I went",
      whyVi: "quá khứ",
      count: 3,
      lastAt: "2026-12-03T20:00:00+07:00",
    },
    {
      kind: "vocab",
      said: "do program",
      better: "write programs",
      whyVi: "",
      count: 1,
      lastAt: "2026-12-04T08:00:00+07:00",
    },
    {
      kind: "grammar",
      said: "He buy",
      better: "He bought",
      whyVi: "",
      count: 1,
      lastAt: "2026-11-20T08:00:00+07:00",
    },
  ],
  words: [
    { en: "pillow", vi: "cái gối", count: 2, ipa: "ˈpɪloʊ" },
    { en: "seat", vi: "chỗ ngồi", count: 1, ipa: "" },
  ],
  mistakesTotal: 3,
  wordsTotal: 2,
};
const on = () => ({ onReview: vi.fn(), onRetry: vi.fn(), voice: vi.fn() });

describe("notebook redesign", () => {
  it("says when a mistake was last made, in a few words", () => {
    expect(agoText("2026-12-04T08:00:00+07:00", NOW)).toBe("hôm nay");
    expect(agoText("2026-12-03T20:00:00+07:00", NOW)).toBe("hôm qua");
    expect(agoText("2026-11-30T08:00:00+07:00", NOW)).toBe("4 ngày trước");
    expect(agoText("2026-10-01T08:00:00+07:00", NOW)).toBe("01/10");
    expect(agoText("", NOW)).toBe("");
  });

  it("shows one list at a time behind two tabs, mistakes first", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const tabs = [...root.querySelectorAll("[role=tab]")];
    expect(tabs.map((t) => t.textContent)).toEqual(["Lỗi hay mắc3", "Từ mới2"]);
    expect(tabs[0]?.getAttribute("aria-selected")).toBe("true");
    expect((root.querySelector("[data-panel=words]") as HTMLElement).hidden).toBe(true);
    (tabs[1] as HTMLButtonElement).click();
    expect((root.querySelector("[data-panel=words]") as HTMLElement).hidden).toBe(false);
    expect((root.querySelector("[data-panel=mistakes]") as HTMLElement).hidden).toBe(true);
  });

  it("keeps the chosen tab when the page is drawn again (Xem thêm)", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    (root.querySelectorAll("[role=tab]")[1] as HTMLButtonElement).click();
    renderNotebook(root, notebookView(book, null, NOW), on());
    expect((root.querySelector("[data-panel=words]") as HTMLElement).hidden).toBe(false);
  });

  it("puts the right sentence first and what was said after, with its kind and when", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const first = root.querySelector("[data-testid=note-mistakes] li") as HTMLElement;
    const order = [...first.querySelectorAll(".note-better, .note-said")].map((n) => n.className);
    expect(order[0]).toContain("note-better");
    expect(first.querySelector(".note-said")?.textContent).toBe("Bạn nói: I go");
    expect(first.querySelector(".note-meta")?.textContent).toContain("Ngữ pháp");
    expect(first.querySelector(".note-meta")?.textContent).toContain("3 lần");
    expect(first.querySelector(".note-meta")?.textContent).toContain("hôm qua");
  });

  it("filters mistakes by kind, offering only the kinds there are", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const chips = [...root.querySelectorAll<HTMLButtonElement>(".kind-chip")];
    expect(chips.map((c) => c.textContent)).toEqual(["Tất cả", "Ngữ pháp", "Từ vựng"]);
    (chips[2] as HTMLButtonElement).click();
    const shown = [...root.querySelectorAll<HTMLElement>("[data-testid=note-mistakes] li")].filter(
      (li) => !li.hidden,
    );
    expect(shown.map((li) => li.querySelector(".note-better")?.textContent)).toEqual([
      "write programs",
    ]);
  });

  it("finds a word as it is typed, in English or Vietnamese, and counts words met again", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const words = () =>
      [...root.querySelectorAll<HTMLElement>("[data-testid=note-words] li")].filter(
        (li) => !li.hidden,
      );
    expect(words()[0]?.textContent).toContain("×2");
    const search = root.querySelector<HTMLInputElement>(
      "[data-testid=word-search]",
    ) as HTMLInputElement;
    search.value = "ngồi";
    search.dispatchEvent(new Event("input"));
    expect(words().map((li) => li.querySelector("strong")?.textContent)).toEqual(["seat"]);
  });

  it("shows each word as a flash card: English and IPA in front, a tap turns it over", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const cards = [...root.querySelectorAll<HTMLElement>(".flash-card")];
    expect(cards[0]?.querySelector(".front")?.textContent).toContain("/ˈpɪloʊ/");
    expect(cards[0]?.querySelector(".back")?.textContent).toContain("cái gối");
    expect(cards[1]?.querySelector(".flash-ipa")).toBeNull(); // no IPA, no empty slashes
    cards[0]?.click();
    expect(cards[0]?.getAttribute("aria-pressed")).toBe("true");
    cards[0]?.click();
    expect(cards[0]?.getAttribute("aria-pressed")).toBe("false");
  });

  it("the speaker reads the word without turning the card", () => {
    const root = document.createElement("div");
    const handlers = on();
    renderNotebook(root, notebookView(book, null, NOW), handlers);
    const li = root.querySelector<HTMLElement>(".flash") as HTMLElement;
    li.querySelector<HTMLButtonElement>(".speak-btn")?.click();
    expect(li.querySelector(".flash-card")?.getAttribute("aria-pressed")).toBe("false");
  });

  it("turns every card at once, and back", () => {
    const root = document.createElement("div");
    renderNotebook(root, notebookView(book, null, NOW), on());
    const all = root.querySelector<HTMLButtonElement>("[data-testid=flip-all]") as HTMLElement;
    const pressed = () =>
      [...root.querySelectorAll(".flash-card")].map((c) => c.getAttribute("aria-pressed"));
    all.click();
    expect(pressed()).toEqual(["true", "true"]);
    all.click();
    expect(pressed()).toEqual(["false", "false"]);
  });

  it("a sound gone wrong in the right word is not shown as 'Bạn nói' the same word", () => {
    const root = document.createElement("div");
    const pron = {
      ...book,
      mistakes: [{ ...book.mistakes[1], kind: "pronunciation", said: "coding", better: "coding" }],
    } as typeof book;
    renderNotebook(root, notebookView(pron, null, NOW), on());
    expect(root.querySelector(".note-said")?.textContent).toBe(
      "Bạn dùng đúng từ, chỉ cần đọc cho chuẩn:",
    );
  });
});
