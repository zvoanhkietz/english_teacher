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

  // the camera stays off until the learner asks for it (it costs a phone its battery)
  await expect(page.getByTestId("camera")).toBeHidden();
  await page.locator('label[for="camera-toggle"]').click();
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
  await expect(page.getByTestId("head-cue")).toBeVisible(); // the cloud beside her head
  await page.getByTestId("chat-toggle").click();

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
  // the learner spoke: how was it? five named stars, an optional comment
  const rating = page.getByTestId("rating-sheet");
  await expect(rating).toBeVisible({ timeout: 30_000 });
  await expect(rating).toContainText("Buổi học hôm nay thế nào?");
  await rating.getByRole("radio", { name: "5 sao: Rất hài lòng" }).click();
  await expect(rating).toContainText("5 sao · Rất hài lòng");
  await page.screenshot({ path: "test-results/rating.png" });
  const sent = page.waitForResponse((r) => r.url().endsWith("/rating") && r.ok());
  await rating.getByRole("button", { name: "Gửi" }).click();
  expect((await (await sent).json()).data.stars).toBe(5);
  await expect(rating).toHaveCount(0);
  await expect(page.getByTestId("rate-later")).toContainText("5 sao", { timeout: 20_000 });
  await expect(page.getByTestId("transcript")).toContainText(/market/i);
  await expect(detail).toContainText("I went");
  // graded (the fake grader answers at once): a score and what to practise
  const report = page.getByTestId("report");
  await expect(report.locator(".overall-value")).toHaveText(/^\d+$/, { timeout: 20_000 });
  await expect(report).toContainText("Cần luyện");
  // talking without a mission never costs XP: no penalty for a lesson this short
  await expect(detail).not.toContainText("−");
  await page.screenshot({ path: "test-results/lesson-detail.png", fullPage: true });

  // it is in the history, and home now knows about it
  await page.getByRole("link", { name: "Lịch sử" }).click();
  await expect(page.getByTestId("history").locator(".lesson-row")).toHaveCount(1);
  await page.getByRole("link", { name: "Trang chủ" }).click();
  await expect(page.getByTestId("home")).toContainText("Bạn đã học 1 buổi");
  await expect(page.getByTestId("last-lesson")).toContainText("điểm buổi gần nhất");
  // after the first lesson: the day's three missions, each with what it pays
  const today = page.getByTestId("today");
  await expect(today.locator(".topic-card")).toHaveCount(3);
  await expect(today.locator(".today-xp").first()).toHaveText(/^\+\d+ XP$/);
  await expect(page.getByTestId("daily-bonus")).toContainText("Đủ cả ba: +30 XP");
  // effort (XP, the week's quest) and competency are two separate cards
  await expect(page.getByTestId("effort")).toContainText(/Lv 1\/10/);
  await expect(page.getByTestId("quest")).toContainText("Tuần này");
  await expect(page.getByTestId("competency")).toContainText("Năng lực");
  await page.getByTestId("effort").screenshot({ path: "test-results/effort.png" });
  // every mission shows how to play, what it takes to pass and how XP works before it starts
  await page.getByTestId("topic-start").first().click();
  const sheet = page.getByTestId("challenge-sheet");
  await expect(sheet).toContainText("Cách chơi");
  await expect(page.getByTestId("pass-rule")).toContainText("đạt từ");
  await expect(sheet).toContainText("Bỏ dở giữa chừng");
  await expect(sheet).toContainText("điểm nỗ lực");
  await expect(sheet.locator(".sheet-title")).toBeInViewport(); // it opens at its top
  await expect(page.getByTestId("challenge-start")).toBeInViewport();
  await page.screenshot({ path: "test-results/challenge-sheet.png", animations: "disabled" });
  await sheet.getByRole("button", { name: "Để sau" }).click();
  await expect(sheet).toHaveCount(0);
  await page.getByRole("link", { name: "Lộ trình" }).click();
  await expect(page.getByTestId("roadmap").locator(".level-block")).toHaveCount(5);
  await page.locator("[data-skill='a1.speak.daily']").click();
  await expect(page.getByTestId("skill-detail")).toContainText("Kể một ngày của mình");
  await page.screenshot({ path: "test-results/roadmap.png", fullPage: true });
  await page.getByRole("link", { name: "Huy hiệu", exact: true }).click();
  await expect(page.getByTestId("badges").locator(".badge-tile").first()).toBeVisible();
  await expect(page.getByTestId("xp-bar").first()).toContainText(/Lv 1\/10/);
  await page.screenshot({ path: "test-results/badges.png", fullPage: true });
  await page.getByRole("link", { name: "Trang chủ" }).click();
  await page.screenshot({ path: "test-results/home.png" });

  // another learner starts with an empty history: the avatar opens the account menu
  await page.getByTestId("switch-profile").click();
  await expect(page.getByTestId("account-menu")).toContainText("Trên máy này");
  await page.getByTestId("menu-profiles").click();
  await page.getByTestId("add-profile").click();
  await page.locator('[name="name"]').fill("Helen");
  await page.locator('[name="kind"]').selectOption("child");
  await page.getByRole("button", { name: "Tạo hồ sơ" }).click();
  await expect(page.getByTestId("home")).toContainText("Chưa có buổi học nào");
  expect(errors).toEqual([]);
});

// Runs after the lesson above (same file, one worker): the fake server takes one call at a time,
// and the lesson test expects an empty profile list.
test("the placement test runs under exam conditions: chat locked, no hints", async ({ page }) => {
  await page.goto("/");
  const form = page.getByTestId("profile-form");
  const add = page.getByTestId("add-profile");
  await expect(form.or(add)).toBeVisible({ timeout: 30_000 });
  if (await add.isVisible()) await add.click();
  await page.locator('[name="name"]').fill("Minh");
  await page.getByRole("button", { name: "Tạo hồ sơ" }).click();
  await expect(page.getByTestId("home")).toContainText("Minh");
  // nobody placed this learner yet: the placement test is offered
  const card = page.getByTestId("placement");
  await expect(card).toContainText("Bài xếp lớp");
  await expect(card).toContainText("+100 XP");
  await expect(card).toContainText("Không có đạt hay trượt");
  await card.screenshot({ path: "test-results/placement-card.png" });
  await page.getByTestId("placement-start").click();
  // its own rules come first: exam conditions, what it pays, what giving up costs
  const sheet = page.getByTestId("challenge-sheet");
  await expect(sheet).toHaveAttribute("data-exam", "true");
  await expect(page.getByTestId("exam-conditions")).toContainText("không có gợi ý");
  await expect(sheet).toContainText("Cách thi");
  await expect(page.getByTestId("pass-rule")).toContainText("Nói ít nhất 8 lượt");
  await expect(sheet).toContainText("+100 XP khi hoàn thành");
  await page.screenshot({ path: "test-results/exam-sheet.png", animations: "disabled" });
  await page.getByTestId("challenge-start").click();
  // on the call: the exam marker is up, the chat is closed and stays closed, no hint to ask for
  await expect(page.locator(".app.has-avatar")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("exam-badge")).toBeVisible();
  await expect(page.locator(".app")).toHaveAttribute("data-exam", "true");
  await expect(page.locator(".app")).toHaveAttribute("data-chat", "closed");
  await expect(page.getByTestId("chat-toggle")).toBeDisabled();
  await page.keyboard.press("c"); // the shortcut does not open it either
  await expect(page.locator(".app")).toHaveAttribute("data-chat", "closed");
  await expect(page.getByTestId("captions")).toBeHidden();
  // the goal on screen is the test's own (eight turns), and it becomes their turn to speak
  await expect(page.getByTestId("lesson-progress")).toContainText("/8 lượt nói");
  await expect(page.locator(".app")).toHaveAttribute("data-turn", /you/, { timeout: 30_000 });
  await expect(page.getByTestId("hint-call")).toBeHidden();
  await expect(page.getByTestId("hint")).toBeHidden();
  await page.screenshot({ path: "test-results/exam-call.png" });
  // ending now asks first, in the exam's words; after the lesson the chat is theirs again
  await page.getByTestId("start").click();
  await expect(page.locator(".end-confirm")).toContainText("Bài kiểm tra chưa xong");
  await page.getByTestId("end-anyway").click();
  await expect(page.getByTestId("lesson-detail")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("mission-result")).toContainText("Bài xếp lớp");
});

// No call here: register a course from home, pay it from the wallet, give it up, see the bill.
test("a course: register, pay from the wallet, give up, read the statement", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  await page.goto("/");
  const form = page.getByTestId("profile-form");
  const add = page.getByTestId("add-profile");
  await expect(form.or(add)).toBeVisible({ timeout: 30_000 });
  if (await add.isVisible()) await add.click();
  await page.locator('[name="name"]').fill("Lan");
  await page.getByRole("button", { name: "Tạo hồ sơ" }).click();
  await expect(page.getByTestId("home")).toContainText("Lan");
  const chip = page.getByTestId("wallet-chip");
  await expect(chip).toContainText("20\u202f000 credit");
  const course = page.getByTestId("course");
  await expect(course).toContainText("phí dùng AI");
  await expect(page.getByTestId("home")).not.toContainText("mô phỏng");
  await page.getByTestId("course-register").click();
  const sheet = page.getByTestId("register-sheet");
  await sheet.getByTestId("course-goal").selectOption("A2");
  await sheet.getByTestId("course-months").selectOption("2");
  await expect(sheet.getByTestId("quote-tuition")).toContainText("2\u202f400 credit");
  await sheet.screenshot({ path: "test-results/course-register.png" });
  await sheet.getByTestId("course-pay").click();
  await expect(course).toContainText("Khoá A2 · 2 tháng");
  await expect(course).toContainText("Quỹ còn 2\u202f400 / 2\u202f400 credit");
  await expect(chip).toContainText("17\u202f600 credit");
  await course.screenshot({ path: "test-results/course-running.png" });
  await course.getByTestId("course-abandon").click();
  await expect(page.getByTestId("confirm")).toContainText("KHÔNG được hoàn credit");
  await page.getByTestId("confirm-yes").click();
  const statement = page.getByTestId("statement");
  await expect(statement).toContainText("Đã bỏ khoá học");
  await expect(statement.getByTestId("statement-reason")).toContainText("bỏ cuộc");
  await expect(statement.getByTestId("statement-refund")).toContainText("0 credit");
  await statement.screenshot({ path: "test-results/course-statement.png" });
  await expect(course).toContainText("Đăng ký khoá học");
  await chip.click();
  await expect(page.getByTestId("wallet-ledger")).toContainText("Nạp vào khoá học");
  await expect(page.getByTestId("past-courses")).toContainText("Đã bỏ khoá học");
  expect(errors).toEqual([]);
});

test.describe("on a phone-sized screen", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  async function noSideScroll(page: Page): Promise<void> {
    const overflow = await page.evaluate(() => {
      const root = document.scrollingElement ?? document.documentElement;
      // nothing visible may stick out to the right (the page itself does not scroll)
      const edges = [...document.querySelectorAll(".shell *")]
        // the roadmap's scenery is clipped decoration: what it draws past the edge is never seen
        .filter(
          (e) =>
            e.getClientRects().length > 0 && !e.closest("[hidden], .call, .h-scroll, .scenery"),
        )
        .map((e) => e.getBoundingClientRect().right);
      return Math.max(root.scrollWidth, ...edges) - window.innerWidth;
    });
    expect(overflow).toBeLessThanOrEqual(1);
  }

  /** The chips in the top bar stay on one line and never cover the logo. */
  async function topBarFits(page: Page): Promise<void> {
    const boxes = await page.evaluate(() => {
      const box = (q: string) => document.querySelector(q)?.getBoundingClientRect() ?? null;
      const chips = [...document.querySelectorAll(".top-right .stat-chip")]
        .filter((e) => e.getClientRects().length > 0)
        .map((e) => e.getBoundingClientRect().height);
      return { brand: box(".brand-mark"), right: box(".top-right"), chips };
    });
    expect(boxes.brand && boxes.right).toBeTruthy();
    expect(boxes.right?.left ?? 0).toBeGreaterThanOrEqual(boxes.brand?.right ?? 0);
    for (const h of boxes.chips) expect(h).toBeLessThanOrEqual(44); // one line each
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
    await topBarFits(page);
    const rail = await page.locator(".rail").boundingBox();
    expect(rail?.y ?? 0).toBeGreaterThan(600); // a bottom bar, not a side bar

    for (const [link, id] of [
      ["Lộ trình", "roadmap"],
      ["Lịch sử", "history"],
      ["Sổ tay", "notebook"],
    ] as const) {
      await page.getByRole("link", { name: link }).click();
      await expect(page.getByTestId(id)).toBeVisible();
      await noSideScroll(page);
      if (id === "roadmap") {
        // the five stages of the dragon stay on one line, even on a narrow phone
        for (const width of [390, 360]) {
          await page.setViewportSize({ width, height: 844 });
          const tops = await page
            .locator(".road-jump .jump")
            .evaluateAll((buttons) =>
              buttons.map((b) => Math.round(b.getBoundingClientRect().top)),
            );
          expect(tops).toHaveLength(5);
          expect(new Set(tops).size, `jump bar at ${width}px`).toBe(1);
        }
        await page.setViewportSize({ width: 390, height: 844 });
      }
    }
    for (const id of ["wallet", "badges-page"]) {
      await page.goto(`/#/${id.replace("-page", "")}`);
      await expect(page.getByTestId(id)).toBeVisible();
      await noSideScroll(page);
      await topBarFits(page);
    }
    // settings and light/dark live in the avatar's menu on phones
    await page.getByTestId("switch-profile").click();
    await expect(page.getByTestId("account-menu")).toBeVisible();
    await page.getByTestId("menu-settings").click();
    await expect(page.getByTestId("settings")).toBeVisible();
    await noSideScroll(page);
    await page.screenshot({ path: "test-results/small-settings.png", fullPage: true });

    // keyboard: Tab reaches the settings form fields with a visible focus ring
    await page.locator('[name="name"]').focus();
    await page.keyboard.press("Tab");
    const focused = await page.evaluate(() => document.activeElement?.tagName);
    expect(focused).toBe("SELECT");
  });

  test("today's missions scroll inside their row, the page does not", async ({ page }) => {
    await page.goto("/");
    // a fresh browser: the learner of the first test has had a lesson, so "Hôm nay" shows
    await page.locator(".profile-card", { hasText: "Kiet" }).first().click({ timeout: 30_000 });
    await expect(page.getByTestId("today")).toBeVisible();
    await noSideScroll(page);
    const row = await page.locator("[data-testid=today] .topic-grid").boundingBox();
    expect((row?.x ?? 0) + (row?.width ?? 0)).toBeLessThanOrEqual(390 + 1);
    const pageWidth = await page.evaluate(() => document.querySelector(".page")?.scrollWidth ?? 0);
    expect(pageWidth).toBeLessThanOrEqual(390);
  });

  test("the admin page fits a phone (admin data stubbed: no Cloudflare login here)", async ({
    page,
  }) => {
    const ok = (data: unknown) => ({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ success: true, data, error: null, meta: null }),
    });
    await page.route("**/api/me", (r) =>
      r.fulfill(ok({ email: "admin@x.vn", local: false, logoutUrl: null, isAdmin: true })),
    );
    await page.route("**/api/admin/overview*", (r) => r.fulfill(ok(ADMIN_OVERVIEW)));
    await page.goto("/");
    // a fresh browser: pick one of the profiles the other tests made
    await page.locator(".profile-card:not(.add)").first().click({ timeout: 30_000 });
    await expect(page.getByTestId("home")).toBeVisible();
    await page.getByTestId("switch-profile").click();
    await page.getByTestId("menu-admin").click();
    const admin = page.getByTestId("admin-page");
    await expect(admin).toContainText("Mức hài lòng");
    await expect(admin).toContainText("Lỗi hệ thống");
    await expect(admin).toContainText("Lý do (AI suy luận)");
    await admin.locator("[data-tab=costs]").click(); // the costs have a tab of their own
    await expect(page.getByTestId("admin-costs")).toContainText("Nguyễn Thị Lan Anh");
    await noSideScroll(page); // the cost table scrolls inside its own box
    const box = await page.locator("[data-testid=admin-costs] .table-scroll").boundingBox();
    expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThanOrEqual(page.viewportSize()?.width ?? 0);
    await page.screenshot({ path: "test-results/small-admin.png", fullPage: true });
    await page
      .getByTestId("admin-costs")
      .screenshot({ path: "test-results/small-admin-costs.png" });
  });
});

const ADMIN_OVERVIEW = {
  days: 30,
  ratings: {
    count: 4,
    average: 3.5,
    stars: { "1": 1, "4": 1, "5": 2 },
    low: [
      {
        lessonId: "l1",
        profileName: "Lan",
        stars: 1,
        comment: "Emma nói nhanh quá, mình không theo kịp được những câu dài và nhiều từ mới.",
        reasonVi: "Emma kể câu chuyện ở tốc độ B1 cho học viên A2; học viên hỏi lại ba lần.",
        at: "2026-12-01T03:00:00Z",
      },
    ],
  },
  groups: [
    {
      kind: "problem",
      area: "speech_recognition",
      count: 3,
      learners: 2,
      open: 2,
      latestVi: "Máy nghe nhầm 'thirty' thành 'dirty'.",
    },
    {
      kind: "issue",
      area: "listening",
      count: 2,
      learners: 1,
      open: 1,
      latestVi: "Không hiểu câu hỏi dài.",
    },
  ],
  items: [
    {
      id: 1,
      lessonId: "l1",
      profileName: "Lan",
      kind: "problem",
      area: "speech_recognition",
      textVi: "Máy nghe nhầm 'thirty' thành 'dirty'.",
      quote: "I am dirty years old",
      source: "grader",
      status: "new",
      at: "2026-12-01T03:00:00Z",
    },
  ],
  learners: [
    {
      profileId: "p1",
      name: "Lan",
      account: "lan.nguyen.very.long.email@example.com",
      lessons: 4,
      minutes: 52,
      averageStars: 2.5,
      issues: ["Không hiểu câu hỏi dài"],
      weakest: { skill: "listening", band: "A2" },
    },
  ],
  digest: {
    createdAt: "2026-12-01T09:00:00Z",
    summary_vi: "Học viên học đều; nghe hiểu là điểm yếu chung.",
    actions: [
      {
        kind: "improve",
        priority: "high",
        title_vi: "Nói chậm hơn ở A2",
        why_vi: "Hai học viên than nhanh.",
      },
    ],
  },
  aiUsage: {
    days: 30,
    usdToCredit: 26,
    countedSince: "2026-12-01T03:00:00Z",
    learners: [
      {
        profileId: "p1",
        name: "Nguyễn Thị Lan Anh",
        account: "lan.anh.nguyen.family@example.com",
        lessons: 12,
        inputTokens: 180,
        outputTokens: 1400,
        cacheReadTokens: 130000,
        cacheWriteTokens: 2000,
        costUsd: 1.234,
        costCredit: 32.1,
        feeCredit: 40,
        marginCredit: 7.9,
      },
    ],
    system: {
      inputTokens: 180,
      outputTokens: 1400,
      cacheReadTokens: 130000,
      cacheWriteTokens: 2000,
      costUsd: 0.02,
      costCredit: 0.5,
    },
    total: {
      lessons: 12,
      inputTokens: 180,
      outputTokens: 1400,
      cacheReadTokens: 130000,
      cacheWriteTokens: 2000,
      costUsd: 1.254,
      costCredit: 32.6,
      feeCredit: 40,
      marginCredit: 7.4,
    },
  },
};
