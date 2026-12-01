import { describe, expect, it, vi } from "vitest";
import { PRON_CARD_MS, type PronShown, pronCardView, showPronCard } from "../../src/ui/pron-card";

const phone = (ipa: string, score = 0.95, heard = ipa) => ({ ipa, score, heard });
const word = (text: string, score: number, ...phones: ReturnType<typeof phone>[]) => ({
  word: text,
  score,
  phones,
});

const TINK: PronShown = {
  text: "I think so.",
  percent: 79,
  words: [
    word("I", 1, phone("aɪ")),
    word("think", 0.75, phone("θ", 0.02, "t"), phone("ɪ"), phone("ŋ"), phone("k")),
    word("so", 0.6, phone("s"), phone("oʊ", 0.3, "ɔ")),
  ],
  tip: { word: "think", ipa: "θ", heard: "t", kind: "swap", tipVi: "Đặt lưỡi giữa hai hàm răng." },
};

const CLEAR: PronShown = { text: "I like it.", percent: 100, words: [word("I", 1)], tip: null };

describe("the pronunciation card", () => {
  it("colours each word and points at the one to try again", () => {
    const vm = pronCardView(TINK);
    expect(vm.tone).toBe("ok");
    expect(vm.percent).toBe("79%");
    expect(vm.words).toEqual([
      { text: "I", tone: "good", focus: false },
      { text: "think", tone: "ok", focus: true },
      { text: "so", tone: "ok", focus: false },
    ]);
    expect(vm.headline).toBe("“think”: /θ/ nghe giống /t/");
    expect(vm.tip).toBe("Đặt lưỡi giữa hai hàm răng.");
  });

  it("says so when the sentence was clear, and gives no tip", () => {
    const vm = pronCardView(CLEAR);
    expect(vm).toMatchObject({ tone: "good", headline: "Phát âm rõ lắm!", tip: "" });
    expect(vm.words.every((w) => !w.focus)).toBe(true);
  });

  it("encourages another try when nothing was plainly wrong but it was not clear", () => {
    const vm = pronCardView({ ...CLEAR, percent: 70 });
    expect(vm).toMatchObject({ tone: "ok", headline: "Khá rõ rồi, thử lại lần nữa nhé" });
    expect(pronCardView({ ...CLEAR, percent: 40 }).tone).toBe("low");
  });

  it("names a dropped final sound and a sound lost inside a word", () => {
    const final = { word: "went", ipa: "t", heard: "", kind: "final", tipVi: "Đọc rõ âm cuối." };
    expect(pronCardView({ ...TINK, tip: final }).headline).toBe("“went”: thiếu âm cuối /t/");
    const lost = { ...final, word: "street", kind: "missing" };
    expect(pronCardView({ ...TINK, tip: lost }).headline).toBe("“street”: thiếu âm /t/");
  });

  it("marks a badly said word low", () => {
    const vm = pronCardView({
      ...TINK,
      words: [word("three", 0.2, phone("θ", 0, "t"))],
      tip: null,
    });
    expect(vm.words[0]?.tone).toBe("low");
  });
});

describe("showing the card", () => {
  it("renders words, the headline and the tip as text, and goes away by itself", () => {
    const host = document.createElement("div");
    const timers: { run: () => void; ms: number }[] = [];
    const card = showPronCard(host, TINK, (run, ms) => timers.push({ run, ms }));
    expect(host.querySelector('[data-testid="pron-card"]')).toBe(card);
    expect(card.getAttribute("role")).toBe("status");
    expect(card.getAttribute("aria-label")).toContain("79%");
    expect([...card.querySelectorAll(".pron-word")].map((n) => n.textContent)).toEqual([
      "I",
      "think",
      "so",
    ]);
    expect(card.querySelector(".pron-word.focus")?.textContent).toBe("think");
    expect(card.querySelector(".pron-percent")?.textContent).toBe("79%");
    expect(card.querySelector(".pron-tip")?.textContent).toBe("Đặt lưỡi giữa hai hàm răng.");
    expect(timers[0]?.ms).toBe(PRON_CARD_MS);
    timers[0]?.run();
    expect(host.querySelector(".pron-card")).toBeNull();
  });

  it("never treats the sentence as HTML", () => {
    const host = document.createElement("div");
    const nasty = { ...CLEAR, words: [word("<img src=x onerror=alert(1)>", 1)] };
    const card = showPronCard(host, nasty, () => undefined);
    expect(card.querySelector("img")).toBeNull();
    expect(card.querySelector(".pron-word")?.textContent).toBe("<img src=x onerror=alert(1)>");
  });

  it("replaces an older card and a round card in the same spot", () => {
    const host = document.createElement("div");
    const round = document.createElement("div");
    round.className = "round-card";
    host.append(round);
    const later = vi.fn();
    showPronCard(host, TINK, later);
    showPronCard(host, CLEAR, later);
    expect(host.querySelectorAll(".pron-card")).toHaveLength(1);
    expect(host.querySelector(".round-card")).toBeNull();
    expect(host.querySelector(".pron-tip")).toBeNull(); // the clear one has no tip
  });
});
