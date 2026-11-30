import { expect, type Page, test } from "@playwright/test";

// The fake microphone plays tests/e2e/fixtures/learner.wav once: 14 s of silence (while the
// teacher greets), then "Yesterday I go to the market and buy some fish.", then silence.
test("a lesson: greeting, learner speaks, teacher corrects, lesson ends", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    // MediaPipe logs its CPU delegate notice at error level; it is informational
    if (m.type() === "error" && !m.text().includes("XNNPACK")) errors.push(`console: ${m.text()}`);
  });
  page.on("response", (r) => {
    if (r.status() >= 400) errors.push(`http ${r.status()}: ${r.url()}`);
  });
  await page.goto("/?probe"); // exposes the avatar's rendered parameters
  // first visit: nobody has a profile yet, so the app asks who is learning
  await expect(page.getByTestId("profile-form")).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: "test-results/profiles.png" });
  await page.locator('[name="name"]').fill("Kiet");
  await page.locator('[name="occupation"]').fill("software engineer");
  await page.getByRole("button", { name: "Tạo hồ sơ" }).click();
  await expect(page.getByTestId("home")).toContainText("Kiet");
  await expect(page.getByTestId("home")).toContainText("Chưa có buổi học nào");
  await page.screenshot({ path: "test-results/home-first.png" });

  // one click starts the call (audio needs the click) and shows the teacher
  await page.getByTestId("start-lesson").click();
  // the rules come first, also for free talk
  await expect(page.getByTestId("challenge-sheet")).toContainText("Điểm kinh nghiệm");
  await page.getByTestId("challenge-start").click();
  await expect(page.locator(".app.has-avatar")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("avatar").locator("canvas")).toBeVisible();
  const start = page.getByTestId("start");

  await expect(page.getByTestId("camera")).toBeVisible(); // fake webcam preview
  // the default teacher (Live2D Mao) really opens her mouth while she speaks: check the value
  // the model renders (her lip-sync parameter), not just the loudness we computed
  await expect
    .poll(
      () =>
        page.evaluate(() => {
          const probe = (window as unknown as { __avatarProbe?: { snapshot: { ParamA?: number } } })
            .__avatarProbe;
          return probe?.snapshot.ParamA ?? 0;
        }),
      { timeout: 20_000, intervals: [100] },
    )
    .toBeGreaterThan(0.2);
  // her body goes with her words: "Hi Kiet!" is heard with a wave and a happy face, although
  // the (fake) teacher wrote no tags
  await expect
    .poll(
      () =>
        page.evaluate(
          () =>
            (window as unknown as { __avatarProbe?: { acted: string[] } }).__avatarProbe?.acted ??
            [],
        ),
      { timeout: 20_000 },
    )
    .toEqual(expect.arrayContaining(["gesture:wave", "mood:happy"]));

  // the conversation panel is hidden by default (listen, don't read); open it
  await expect(page.locator(".app")).toHaveAttribute("data-chat", "closed");
  await expect(page.getByTestId("captions")).toBeHidden();
  await page.screenshot({ path: "test-results/chat-closed.png" });
  await page.getByTestId("chat-toggle").click();
  await expect(page.getByTestId("head-cue")).toBeVisible(); // cue over her head with chat open

  // the turn bar shows whose turn it is
  await expect(page.getByTestId("turn")).toHaveAttribute("data-turn", /emma|you/);

  const captions = page.getByTestId("captions"); // conversation panel (default tab)
  await expect(captions.locator(".caption.teacher").first()).toBeVisible();

  await expect(captions.locator(".caption.learner").first()).toContainText(/market/i, {
    timeout: 60_000,
  });
  await expect(page.getByRole("button", { name: /Sửa lỗi \(\d+\)/ })).toBeVisible();
  await page.getByRole("button", { name: /Sửa lỗi/ }).click();
  await expect(page.getByTestId("corrections").locator(".card").first()).toBeVisible();
  await page.getByRole("button", { name: "Hội thoại", exact: true }).click();
  await expect
    .poll(() => captions.locator(".caption.teacher").count(), { timeout: 60_000 })
    .toBeGreaterThanOrEqual(2);

  await page.screenshot({ path: "test-results/lesson-mid.png" });
  await page.keyboard.press("d");
  await expect(page.getByTestId("metrics")).toContainText("p50");
  const metrics = await page.getByTestId("metrics").textContent();
  test.info().annotations.push({ type: "metrics", description: metrics ?? "" });

  // the lesson shows its progress; ending this early asks first
  await expect(page.getByTestId("lesson-progress")).toContainText("lượt nói");
  await start.click(); // end lesson
  await expect(page.getByTestId("keep-learning")).toBeVisible();
  await page.getByTestId("end-anyway").click();
  // the saved lesson opens: what was said and what was corrected
  const detail = page.getByTestId("lesson-detail");
  await expect(detail).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("transcript")).toContainText(/market/i);
  await expect(detail).toContainText("I went");
  // graded (the fake grader answers at once): a score and what to practise
  const report = page.getByTestId("report");
  await expect(report.locator(".overall-value")).toHaveText(/^\d+$/, { timeout: 20_000 });
  await expect(report).toContainText("Cần luyện");
  // the game: a lesson this short counts as stopped early; the penalty stops at 0 XP
  const xp = page.getByTestId("lesson-xp");
  await expect(xp).toContainText("Buổi học chưa đủ 3 phút", { timeout: 20_000 });
  await expect(xp).toContainText("XP đã về 0");
  await page.screenshot({ path: "test-results/lesson-detail.png", fullPage: true });

  // it is in the history, and home now knows about it
  await page.getByRole("link", { name: "Lịch sử" }).click();
  await expect(page.getByTestId("history").locator(".lesson-row")).toHaveCount(1);
  await page.getByRole("link", { name: "Trang chủ" }).click();
  await expect(page.getByTestId("home")).toContainText("Bạn đã học 1 buổi");
  await expect(page.getByTestId("last-lesson")).toContainText("điểm buổi gần nhất");
  // after the first lesson: three topics to choose from, and the roadmap
  await expect(page.getByTestId("topics").locator(".topic-card")).toHaveCount(3);
  // a challenge shows how to play and how XP works before it starts
  await page.getByTestId("topic-start").first().click();
  const sheet = page.getByTestId("challenge-sheet");
  await expect(sheet).toContainText("Cách chơi");
  await expect(sheet).toContainText("XP không xuống dưới 0");
  await page.screenshot({ path: "test-results/challenge-sheet.png" });
  await sheet.getByRole("button", { name: "Để sau" }).click();
  await expect(sheet).toHaveCount(0);
  await page.getByRole("link", { name: "Lộ trình" }).click();
  await expect(page.getByTestId("roadmap").locator(".level-block")).toHaveCount(4);
  await page.locator("[data-skill='a1.speak.daily']").click();
  await expect(page.getByTestId("skill-detail")).toContainText("Kể một ngày của mình");
  await page.screenshot({ path: "test-results/roadmap.png", fullPage: true });
  await page.getByRole("link", { name: "Huy hiệu", exact: true }).click();
  await expect(page.getByTestId("badges").locator(".badge-tile").first()).toBeVisible();
  await expect(page.getByTestId("xp-bar").first()).toContainText("Cấp 1");
  await page.screenshot({ path: "test-results/badges.png", fullPage: true });
  await page.getByRole("link", { name: "Trang chủ" }).click();
  await page.screenshot({ path: "test-results/home.png" });

  // another learner starts with an empty history
  await page.getByTestId("switch-profile").click();
  await page.getByTestId("add-profile").click();
  await page.locator('[name="name"]').fill("Helen");
  await page.locator('[name="kind"]').selectOption("child");
  await page.getByRole("button", { name: "Tạo hồ sơ" }).click();
  await expect(page.getByTestId("home")).toContainText("Chưa có buổi học nào");
  expect(errors).toEqual([]);
});

// Runs after the lesson above (same file, one worker): the fake server takes one call at a time,
// and the lesson test expects an empty profile list.
test.describe("on a phone-sized screen", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  async function noSideScroll(page: Page): Promise<void> {
    const overflow = await page.evaluate(() => {
      const root = document.scrollingElement ?? document.documentElement;
      // nothing visible may stick out to the right (the page itself does not scroll)
      const edges = [...document.querySelectorAll(".shell *")]
        .filter((e) => e.getClientRects().length > 0 && !e.closest("[hidden], .call, .h-scroll"))
        .map((e) => e.getBoundingClientRect().right);
      return Math.max(root.scrollWidth, ...edges) - window.innerWidth;
    });
    expect(overflow).toBeLessThanOrEqual(1);
  }

  test("pages fit a phone screen and the rail moves to the bottom", async ({ page }) => {
    await page.goto("/");
    // other tests may have made profiles already: open the form either way
    const form = page.getByTestId("profile-form");
    const add = page.getByTestId("add-profile");
    await expect(form.or(add)).toBeVisible({ timeout: 30_000 });
    if (await add.isVisible()) await add.click();
    await page.locator('[name="name"]').fill("Lan");
    await page.locator('[name="name"]').press("Enter"); // the keyboard is enough to submit
    await expect(page.getByTestId("home")).toContainText("Lan");
    await noSideScroll(page);
    const rail = await page.locator(".rail").boundingBox();
    expect(rail?.y ?? 0).toBeGreaterThan(600); // a bottom bar, not a side bar

    for (const [link, id] of [
      ["Lộ trình", "roadmap"],
      ["Lịch sử", "history"],
      ["Sổ tay", "notebook"],
      ["Cài đặt", "settings"],
    ] as const) {
      await page.getByRole("link", { name: link }).click();
      await expect(page.getByTestId(id)).toBeVisible();
      await noSideScroll(page);
    }
    await page.screenshot({ path: "test-results/small-settings.png", fullPage: true });

    // keyboard: Tab reaches the settings form fields with a visible focus ring
    await page.locator('[name="name"]').focus();
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => document.activeElement?.tagName);
    expect(focused).toBe("SELECT");
  });
});
