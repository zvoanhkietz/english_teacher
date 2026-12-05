import { afterEach, describe, expect, it, vi } from "vitest";
import { LOCAL_ME, meSchema, SESSION_EXPIRED, safeLogoutUrl } from "../../src/api/account-schema";
import { ApiClient } from "../../src/api/client";
import { account, accountLine, onAccount, setAccount } from "../../src/state/account";
import { AccountMenu, accountMenuView, LOGOUT_CONFIRM } from "../../src/ui/account-menu";
import {
  BACK_TEXT,
  busyText,
  busyTitle,
  ConnectionBanner,
  isBusy,
  LESSON_WAITS_TEXT,
  OFFLINE_TEXT,
  paintBanner,
  showNotice,
} from "../../src/ui/connection";
import { el } from "../../src/ui/dom";
import {
  attachPullToRefresh,
  PULL_THRESHOLD,
  pullLabel,
  pullOffset,
  pullState,
} from "../../src/ui/pull-refresh";

const json = (status: number, body: unknown): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

function fakeTimers() {
  const pending: Array<{ run: () => void; id: number }> = [];
  let next = 1;
  return {
    pending,
    timers: {
      set: (run: () => void) => {
        pending.push({ run, id: next });
        return next++;
      },
      clear: (id: number) => {
        const i = pending.findIndex((p) => p.id === id);
        if (i >= 0) pending.splice(i, 1);
      },
    },
    fire: () => pending.shift()?.run(),
  };
}

afterEach(() => {
  setAccount(LOCAL_ME);
  document.body.replaceChildren();
});

describe("pull to refresh", () => {
  it("turns finger travel into a state, an offset and words", () => {
    expect(pullState(0)).toBe("idle");
    expect(pullState(-20)).toBe("idle");
    expect(pullState(30)).toBe("pulling");
    expect(pullState(PULL_THRESHOLD)).toBe("ready");
    expect(pullOffset(40)).toBe(20);
    expect(pullOffset(500)).toBe(55); // the arrow stops following
    expect(pullOffset(-10)).toBe(0);
    expect(pullLabel("ready")).toBe("Thả để tải lại");
    expect(pullLabel("pulling")).toBe("Kéo xuống để tải lại");
  });

  function touch(target: HTMLElement, type: string, y: number): void {
    const event = new Event(type) as Event & { touches: { clientY: number }[] };
    Object.defineProperty(event, "touches", { value: type === "touchend" ? [] : [{ clientY: y }] });
    target.dispatchEvent(event);
  }

  it("reloads only after a long enough pull from the top, and never when disabled", () => {
    const parent = el("div");
    const page = el("section");
    parent.append(page);
    const onRefresh = vi.fn();
    let enabled = true;
    const box = attachPullToRefresh(page, { enabled: () => enabled, onRefresh });
    expect(box.nextElementSibling).toBe(page);
    touch(page, "touchstart", 100);
    touch(page, "touchmove", 140);
    expect(box.hidden).toBe(false);
    expect(box.dataset.state).toBe("pulling");
    touch(page, "touchend", 140);
    expect(onRefresh).not.toHaveBeenCalled(); // not far enough
    touch(page, "touchstart", 100);
    touch(page, "touchmove", 200);
    expect(box.textContent).toBe("Thả để tải lại");
    touch(page, "touchend", 200);
    expect(onRefresh).toHaveBeenCalledOnce();
    expect(box.hidden).toBe(true);
    enabled = false; // the call screen / a lesson
    touch(page, "touchstart", 100);
    touch(page, "touchmove", 300);
    touch(page, "touchend", 300);
    expect(onRefresh).toHaveBeenCalledOnce();
    enabled = true;
    page.scrollTop = 50; // scrolled down: a pull is a scroll
    Object.defineProperty(page, "scrollTop", { value: 50, configurable: true });
    touch(page, "touchstart", 100);
    touch(page, "touchmove", 300);
    touch(page, "touchend", 300);
    expect(onRefresh).toHaveBeenCalledOnce();
  });
});

describe("the connection strip", () => {
  it("waits before saying the connection is lost, and says when it is back", () => {
    const shown: string[] = [];
    const t = fakeTimers();
    const banner = new ConnectionBanner((s) => shown.push(s), t.timers);
    banner.update(false); // starting up
    expect(t.pending).toHaveLength(0);
    banner.update(true);
    banner.update(false);
    banner.update(true); // back within 3 s: never shown
    expect(shown).toEqual([]);
    expect(t.pending).toHaveLength(0);
    banner.update(false);
    t.fire();
    expect(shown).toEqual(["offline"]);
    banner.update(false); // still trying: nothing new
    banner.update(true);
    expect(shown).toEqual(["offline", "back"]);
    banner.update(true);
    t.fire();
    expect(shown).toEqual(["offline", "back", "hidden"]);
  });

  it("paints the strip for each state", () => {
    const strip = el("div");
    paintBanner(strip, "offline");
    expect(strip.textContent).toBe(OFFLINE_TEXT);
    paintBanner(strip, "back");
    expect(strip.textContent).toBe(BACK_TEXT);
    expect(strip.dataset.state).toBe("back");
    paintBanner(strip, "hidden");
    expect(strip.hidden).toBe(true);
    paintBanner(strip, "offline", true); // mid-lesson: the lesson waits for them
    expect(strip.textContent).toBe(LESSON_WAITS_TEXT);
  });
});

describe("a lesson that cannot start", () => {
  it("explains with the server's words or ours", () => {
    expect(isBusy("lesson_busy") && isBusy("server_busy")).toBe(true);
    expect(isBusy("llm_down")).toBe(false);
    expect(busyText("lesson_busy", "")).toContain("thiết bị khác");
    expect(busyText("server_busy", null)).toContain("Emma đang bận");
    expect(busyText("lesson_busy", " Đang học ở iPhone. ")).toBe("Đang học ở iPhone.");
    expect(busyTitle("lesson_busy")).toBe("Đang học ở thiết bị khác");
  });

  it("also while Emma's ears and voice are restarting: try again in half a minute", () => {
    expect(isBusy("speech_starting")).toBe(true);
    expect(busyTitle("speech_starting")).toBe("Emma đang khởi động lại");
    expect(busyText("speech_starting", null)).toContain("nửa phút");
    expect(busyText("speech_starting", "Emma đang khởi động lại, bạn thử lại sau nhé.")).toBe(
      "Emma đang khởi động lại, bạn thử lại sau nhé.",
    );
  });

  it("also when the learner may not start yet: no course, no placement, no chat time left", () => {
    for (const code of ["no_course", "needs_placement", "free_talk_used_up", "missions_used_up"]) {
      expect(isBusy(code)).toBe(true);
    }
    expect(busyTitle("no_course")).toBe("Chưa có khoá học");
    expect(busyTitle("missions_used_up")).toBe("Đủ giờ nhiệm vụ hôm nay");
    expect(busyText("needs_placement", null)).toContain("xếp lớp");
    expect(isBusy("toString")).toBe(false); // only our own codes
  });

  it("shows a dialog that closes, with an optional main action", () => {
    const root = el("div");
    document.body.append(root);
    const box = showNotice(root, "Emma đang bận", "<b>x</b>");
    expect(box.querySelector("b")).toBeNull(); // text, never HTML
    (box.querySelector("button") as HTMLButtonElement).click();
    expect(root.querySelector(".notice-overlay")).toBeNull();
    const run = vi.fn();
    const again = showNotice(root, "Cần đăng nhập lại", SESSION_EXPIRED, {
      label: "Tải lại trang",
      run,
    });
    const buttons = again.querySelectorAll("button");
    expect(buttons[0]?.textContent).toBe("Tải lại trang");
    buttons[0]?.click();
    expect(run).toHaveBeenCalled();
    again.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(root.querySelector(".notice-overlay")).toBeNull();
  });
});

describe("the account", () => {
  it("parses /api/me and only follows a same-site logout path", () => {
    expect(meSchema.parse({})).toEqual({
      email: null,
      local: false,
      logoutUrl: null,
      isAdmin: false,
    });
    expect(
      meSchema.parse({
        email: "a@b.vn",
        local: false,
        logoutUrl: "/cdn-cgi/access/logout",
        isAdmin: false,
      }),
    ).toMatchObject({ email: "a@b.vn" });
    expect(safeLogoutUrl("/cdn-cgi/access/logout")).toBe("/cdn-cgi/access/logout");
    expect(safeLogoutUrl("https://evil.example/x")).toBeNull();
    expect(safeLogoutUrl("//evil.example")).toBeNull();
    expect(safeLogoutUrl(null)).toBeNull();
  });

  it("keeps who is signed in and tells listeners", () => {
    const seen = vi.fn();
    const stop = onAccount(seen);
    setAccount({
      email: "me@x.vn",
      local: false,
      logoutUrl: "/cdn-cgi/access/logout",
      isAdmin: false,
    });
    expect(account().email).toBe("me@x.vn");
    expect(seen).toHaveBeenCalledOnce();
    stop();
    expect(accountLine(account())).toBe("Tài khoản: me@x.vn");
    expect(accountLine(LOCAL_ME)).toBeNull();
  });

  it("reads /api/me; an older server without it means this Mac; an expired login is reported", async () => {
    const onSessionExpired = vi.fn();
    const replies = [
      json(200, {
        success: true,
        data: { email: "a@b.vn", local: false, logoutUrl: "/out" },
        error: null,
        meta: null,
      }),
      json(404, {
        success: false,
        data: null,
        error: { code: "not_found", messageVi: "x" },
        meta: null,
      }),
      new Response(null, { status: 200 }),
    ];
    const fetch = vi.fn(async (_u: string, _i: RequestInit) => replies.shift() as Response);
    const api = new ApiClient({ fetch, fetchToken: async () => "t", onSessionExpired });
    expect((await api.me()).email).toBe("a@b.vn");
    expect(fetch.mock.calls[0]?.[1]?.redirect).toBe("manual");
    expect(await api.me()).toEqual(LOCAL_ME);
    const redirected = { type: "opaqueredirect", status: 0, ok: false } as unknown as Response;
    replies.splice(0, 1, redirected);
    await expect(api.me()).rejects.toMatchObject({ code: "session_expired" });
    expect(onSessionExpired).toHaveBeenCalledOnce();
  });

  it("the avatar menu shows the account, switches profile and logs out after a confirm", () => {
    const top = el("div");
    const button = el("button", { type: "button" });
    top.append(button);
    document.body.append(top);
    const go = vi.fn();
    const leave = vi.fn();
    let ok = false;
    const me = {
      email: "me@x.vn",
      local: false,
      logoutUrl: "/cdn-cgi/access/logout",
      isAdmin: false,
    };
    const menu = new AccountMenu(button, {
      go,
      leave,
      confirm: (text) => {
        expect(text).toBe(LOGOUT_CONFIRM);
        return ok;
      },
      view: () => accountMenuView(me, "Kiet"),
    });
    expect(menu.panel.hidden).toBe(true);
    button.click();
    expect(menu.panel.hidden).toBe(false);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(menu.panel.textContent).toContain("Tài khoản: me@x.vn");
    (menu.panel.querySelector("[data-testid=menu-profiles]") as HTMLElement).click();
    expect(go).toHaveBeenCalledWith("#/profiles");
    expect(menu.panel.hidden).toBe(true);
    button.click();
    const out = menu.panel.querySelector("[data-testid=logout]") as HTMLElement;
    out.click();
    expect(leave).not.toHaveBeenCalled(); // said no
    ok = true;
    out.click();
    expect(leave).toHaveBeenCalledWith("/cdn-cgi/access/logout");
    document.body.click(); // a click elsewhere closes it
    expect(menu.panel.hidden).toBe(true);
    const local = accountMenuView(LOCAL_ME, "Kiet");
    expect(local.logoutUrl).toBeNull();
    expect(local.accountText).toContain("Trên máy này");
  });
});
