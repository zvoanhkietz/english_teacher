import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiClient } from "../../src/api/client";
import type { Game } from "../../src/api/schemas";
import { badgesView, howToEarn, renderBadges } from "../../src/pages/badges";
import { NOTHING_MEASURED } from "../../src/pages/home";
import { notebookView, renderNotebook } from "../../src/pages/notebook";
import { type EvidenceShown, lessonRadar, lessonRadarView } from "../../src/ui/competency";
import { infoTip, TERMS } from "../../src/ui/info-tip";
import { loadMoreButton } from "../../src/ui/load-more";
import { sayEnglish, speakerButton } from "../../src/ui/speaker";
import {
  applyStoredTheme,
  currentTheme,
  otherTheme,
  saveTheme,
  storedTheme,
  themeButton,
} from "../../src/ui/theme";

const NOW = new Date(2026, 11, 2, 9, 0);
const flush = () => new Promise((r) => setTimeout(r, 0));

describe("light and dark", () => {
  afterEach(() => {
    localStorage.clear();
    delete document.documentElement.dataset.theme;
  });

  it("follows the system until a choice is made, and remembers the choice", () => {
    expect(currentTheme(null, true)).toBe("dark");
    expect(currentTheme(null, false)).toBe("light");
    expect(currentTheme("light", true)).toBe("light");
    expect(otherTheme("dark")).toBe("light");
    const store = new Map<string, string>();
    const fake = {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
    };
    expect(storedTheme(fake)).toBeNull();
    saveTheme(fake, "dark");
    expect(storedTheme(fake)).toBe("dark");
    store.set("emma.theme", "purple");
    expect(storedTheme(fake)).toBeNull(); // only the two known values
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    };
    expect(storedTheme(broken)).toBeNull();
    expect(() => saveTheme(broken, "light")).not.toThrow();
    expect(storedTheme(null)).toBeNull();
  });

  it("the moon/sun button switches the page and is remembered", () => {
    const root = document.documentElement;
    root.dataset.theme = "light";
    const button = themeButton(root);
    expect(button.getAttribute("aria-label")).toBe("Chuyển sang nền tối");
    button.click();
    expect(root.dataset.theme).toBe("dark");
    expect(localStorage.getItem("emma.theme")).toBe("dark");
    expect(button.getAttribute("aria-label")).toBe("Chuyển sang nền sáng");
    delete root.dataset.theme;
    applyStoredTheme(root);
    expect(root.dataset.theme).toBe("dark");
  });
});

describe("info tips", () => {
  it("opens on a tap, closes with Escape, and only one is open at a time", () => {
    const a = infoTip("Năng lực là gì?", TERMS);
    const b = infoTip("Nỗ lực là gì?", ["Cấp = XP"]);
    document.body.append(a, b);
    const [btnA, btnB] = [a, b].map((t) => t.querySelector("button") as HTMLButtonElement);
    const popA = a.querySelector(".info-pop") as HTMLElement;
    expect(popA.hidden).toBe(true);
    btnA?.click();
    expect(popA.hidden).toBe(false);
    expect(btnA?.getAttribute("aria-expanded")).toBe("true");
    expect(popA.textContent).toContain("Rồng của bạn = trình độ chung");
    btnB?.click();
    expect(popA.hidden).toBe(true); // the other one closed
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect((b.querySelector(".info-pop") as HTMLElement).hidden).toBe(true);
    btnA?.click();
    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(popA.hidden).toBe(true);
    a.remove();
    b.remove();
  });
});

describe("Xem thêm", () => {
  it("asks once and waits for the page to be drawn again", () => {
    const more = vi.fn();
    const button = loadMoreButton(more);
    button.click();
    button.click();
    expect(more).toHaveBeenCalledOnce();
    expect(button.disabled).toBe(true);
  });
});

describe("reading English aloud", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("falls back to the browser's English voice when Emma's voice fails", async () => {
    const spoken: { text: string; lang: string }[] = [];
    class Utterance extends EventTarget {
      lang = "";
      rate = 1;
      constructor(readonly text: string) {
        super();
      }
    }
    vi.stubGlobal("SpeechSynthesisUtterance", Utterance);
    vi.stubGlobal("speechSynthesis", {
      cancel: vi.fn(),
      speak: (u: Utterance) => {
        spoken.push({ text: u.text, lang: u.lang });
        u.dispatchEvent(new Event("end"));
      },
    });
    await sayEnglish("I went", () => Promise.reject(new Error("offline")));
    expect(spoken).toEqual([{ text: "I went", lang: "en-US" }]);
  });

  it("a speaker button shows that it plays and reads its own text", async () => {
    const voice = vi.fn(() => Promise.reject(new Error("no")));
    vi.stubGlobal("speechSynthesis", undefined);
    const button = speakerButton("pillow", voice);
    expect(button.getAttribute("aria-label")).toBe("Nghe: pillow");
    button.click();
    expect(button.classList.contains("playing")).toBe(true);
    await flush();
    await flush();
    expect(voice).toHaveBeenCalledWith("pillow");
    expect(button.classList.contains("playing")).toBe(false);
  });
});

describe("notebook", () => {
  const book = {
    mistakes: [
      { kind: "grammar", said: "I go", better: "I went", whyVi: "quá khứ", count: 2, lastAt: "" },
    ],
    words: [{ en: "pillow", vi: "cái gối", count: 1 }],
    mistakesTotal: 25,
    wordsTotal: 1,
  };

  it("shows the totals, a speaker on every item and Xem thêm when more are waiting", () => {
    const vm = notebookView(book, null);
    expect(vm).toMatchObject({
      mistakesTitle: "Lỗi hay mắc (25)",
      wordsTitle: "Từ mới (1)",
      moreMistakes: true,
      moreWords: false,
    });
    const root = document.createElement("div");
    const onMore = vi.fn();
    renderNotebook(root, vm, { onReview: vi.fn(), onRetry: vi.fn(), onMore, voice: vi.fn() });
    const speakers = [...root.querySelectorAll(".speak-btn")].map((b) =>
      b.getAttribute("aria-label"),
    );
    expect(speakers).toEqual(["Nghe: I went", "Nghe: pillow"]);
    const more = root.querySelectorAll("[data-testid=load-more]");
    expect(more).toHaveLength(1);
    (more[0] as HTMLButtonElement).click();
    expect(onMore).toHaveBeenCalled();
    const old = notebookView({ mistakes: book.mistakes, words: book.words }, null);
    expect(old.moreMistakes).toBe(false); // a server without totals: everything is shown
  });
});

describe("badges", () => {
  const summary = {
    level: 3,
    xp: 10,
    xpNeeded: 190,
    realm: "A2",
    floors: 10,
    bar: 700,
    barNeeded: 6600,
    full: false,
    streak: 2,
    bestStreak: 4,
    totalXp: 400,
  };
  const game: Game = {
    summary,
    badges: [
      {
        id: "streak_7",
        titleVi: "7 ngày",
        descriptionVi: "Học 7 ngày liền",
        icon: "",
        earnedAt: null,
      },
      { id: "level_5", titleVi: "Cấp 5", descriptionVi: "Lên cấp 5", icon: "", earnedAt: null },
      {
        id: "first_lesson",
        titleVi: "Buổi đầu",
        descriptionVi: "Học buổi đầu",
        icon: "",
        earnedAt: "2026-12-01T00:00:00Z",
      },
    ],
    ledger: [],
    quest: null,
  };

  it("says how to earn each badge and how far along the learner is", () => {
    expect(howToEarn("streak_7", "Học 7 ngày liền", summary, false)).toEqual([
      "Học 7 ngày liền",
      "Chuỗi hiện tại: 2/7 ngày liên tiếp có buổi học được tính.",
    ]);
    expect(howToEarn("level_5", "Lên cấp 5", summary, false)[1]).toBe(
      "Huy hiệu của thang XP cũ (Lv 5).",
    );
    expect(howToEarn("realm_B1", "Vượt ải B1", summary, false)[1]).toBe(
      "Rồng của bạn: Fledgling, Lv 3/10.",
    );
    expect(howToEarn("roadmap_B1", "x", summary, false)[1]).toContain("Lộ trình");
    expect(howToEarn("first_lesson", "x", summary, true)[1]).toBe("Bạn đã có huy hiệu này.");
    const root = document.createElement("div");
    const onMore = vi.fn();
    renderBadges(root, badgesView({ ...game, ledger: [] }, NOW, null, true), {
      onRetry: vi.fn(),
      onMore,
    });
    const tips = root.querySelectorAll(".badge-tile .info-btn");
    expect(tips).toHaveLength(3);
    expect(tips[0]?.getAttribute("aria-label")).toContain("Cách đạt huy hiệu");
    // no ledger lines: nothing more to load
    expect(root.querySelector("[data-testid=load-more]")).toBeNull();
  });

  it("offers older ledger lines when the page was full", () => {
    const line = {
      lessonId: null,
      reason: "mission_done",
      detail: "",
      delta: 70,
      applied: 70,
      levelAfter: 1,
      xpAfter: 70,
      at: "2026-12-01T00:00:00Z",
      missionId: null,
    };
    const root = document.createElement("div");
    const onMore = vi.fn();
    const vm = badgesView({ ...game, ledger: [line as never] }, NOW, null, true);
    renderBadges(root, vm, { onRetry: vi.fn(), onMore });
    (root.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    expect(onMore).toHaveBeenCalled();
  });
});

describe("the report's radar", () => {
  const evidence = (skill: string, before: number, after: number): EvidenceShown => ({
    skill,
    source: "measured",
    detail: "",
    weight: 0.5,
    value: after,
    before,
    after,
  });

  it("is the same six-skill chart as home, with the lesson's change on it", () => {
    const now = {
      ...NOTHING_MEASURED,
      skills: NOTHING_MEASURED.skills.map((s) =>
        s.skill === "grammar" ? { ...s, points: 230, band: "B1", measured: true } : s,
      ),
    };
    const vm = lessonRadarView(now, [evidence("fluency", 140, 152), evidence("fluency", 152, 160)]);
    expect(vm?.rows.map((r) => r.key)).toEqual([
      "listening",
      "fluency",
      "grammar",
      "pronunciation",
      "vocabulary",
      "interaction",
    ]);
    const fluency = vm?.rows.find((r) => r.key === "fluency");
    expect(fluency).toMatchObject({ points: 160, before: 140, band: "A2", measured: true });
    expect(vm?.rows.find((r) => r.key === "grammar")).toMatchObject({ points: 230, before: null });
    expect(vm?.rings.map((r) => r.label)).toEqual(["A1", "A2", "B1", "B2", "C1"]);
    const svg = vm ? lessonRadar(vm) : null;
    expect(svg?.querySelector(".tri-before")).not.toBeNull();
    expect(svg?.getAttribute("data-testid")).toBe("lesson-radar");
    expect(lessonRadarView(null, [])).toBeNull();
    const still = lessonRadarView(now, []);
    expect(still && lessonRadar(still).querySelector(".tri-before")).toBeNull();
  });
});

describe("api paging and voice", () => {
  const reply = (body: unknown): Response =>
    ({
      status: 200,
      ok: true,
      json: async () => body,
      blob: async () => new Blob(["RIFF"]),
    }) as unknown as Response;

  it("asks for pages and for Emma's voice with the token", async () => {
    const fetch = vi.fn(async (_url: string, _init: RequestInit) =>
      reply({
        success: true,
        data: { mistakes: [], words: [], summary: null },
        error: null,
        meta: null,
      }),
    );
    const api = new ApiClient({ fetch, fetchToken: async () => "tok" });
    await api.notebook("p1", 40);
    expect(fetch.mock.calls[0]?.[0]).toBe("/api/profiles/p1/notebook?limit=40");
    await api.game("p1", 20, 40).catch(() => undefined);
    expect(fetch.mock.calls[1]?.[0]).toBe("/api/profiles/p1/game?limit=20&offset=40");
    const blob = await api.speak("I went to the market.");
    expect(blob.size).toBeGreaterThan(0);
    expect(fetch.mock.calls[2]?.[0]).toBe("/api/speak?text=I%20went%20to%20the%20market.");
    const headers = (fetch.mock.calls[2]?.[1]?.headers ?? {}) as Record<string, string>;
    expect(headers["X-Tutor-Token"]).toBe("tok");
  });
});
