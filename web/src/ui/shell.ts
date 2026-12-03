/**
 * App frame. Wide screens: a top bar (logo, tabs, streak and level, settings, profile).
 * Phones: the same tabs become a bottom bar with a big "Học" button in the middle, like an app.
 * The call screen stays in the document while hidden so the avatar and the audio pipeline are
 * loaded only once; during a lesson the frame steps aside so the call fills the screen.
 */

import type { RouteName } from "../router";
import { coin } from "./amounts";
import { el } from "./dom";
import { dragonArt } from "./dragon";
import { type LineIcon, lineIcon } from "./icons";
import { credit, vnd } from "./statement";
import { themeButton } from "./theme";
import type { XpBarView } from "./xp";

export type RailLink = "home" | "roadmap" | "notebook" | "history" | "badges" | "settings";

export interface ShellElements {
  readonly root: HTMLElement;
  readonly page: HTMLElement;
  readonly call: HTMLElement;
  readonly rail: HTMLElement;
  readonly links: Readonly<Record<RailLink, HTMLAnchorElement>>;
  /** Starts a free-talk lesson from anywhere (the round button on phones). */
  readonly learnButton: HTMLButtonElement;
  readonly profileButton: HTMLButtonElement;
  readonly profileFace: HTMLElement;
  readonly profileName: HTMLElement;
  /** Streak and level chips in the top bar. */
  readonly railXp: HTMLElement;
  /** The credit in the wallet; opens the wallet. */
  readonly walletChip: HTMLAnchorElement;
  readonly toast: HTMLElement;
  /** A strip at the top when the server cannot be reached. */
  readonly banner: HTMLElement;
  /** A strip at the top while an admin looks at a learner's profile (support view). */
  readonly supportBar: HTMLElement;
  readonly supportText: HTMLElement;
  readonly supportExit: HTMLButtonElement;
}

export interface ShellView {
  readonly route: RouteName;
  readonly profileName: string | null;
  readonly profileInitial: string;
  readonly profileHue: number;
  /** During a lesson the learner stays on the call until they end it. */
  readonly lessonActive: boolean;
  /** Level and streak, once known. */
  readonly xp: XpBarView | null;
  /** Credit in the wallet, once known. */
  readonly balance?: number | null;
  /** The learner an admin is looking at (support view); null: the admin's own profile. */
  readonly support?: string | null;
}

/** Which tab is highlighted for a route (a lesson's report belongs to the history). */
export function activeLink(route: RouteName): RailLink | null {
  if (route === "home") return "home";
  if (route === "roadmap") return "roadmap";
  if (route === "badges") return "badges";
  if (route === "notebook") return "notebook";
  if (route === "settings") return "settings";
  if (route === "history" || route === "lessonDetail") return "history";
  return null;
}

function tab(href: string, label: string, name: LineIcon): HTMLAnchorElement {
  return el("a", { class: "rail-link", href }, [
    lineIcon(name, 22),
    el("span", { class: "rail-label", text: label }),
  ]);
}

function brand(): HTMLElement {
  return el("a", { class: "brand", href: "#/home", "aria-label": "Emma" }, [
    el("span", { class: "brand-mark" }, [lineIcon("audio", 20)]),
    el("span", { class: "brand-name", text: "Emma" }),
  ]);
}

export function buildShell(call: HTMLElement): ShellElements {
  const links = {
    home: tab("#/home", "Trang chủ", "home"),
    roadmap: tab("#/roadmap", "Lộ trình", "route"),
    notebook: tab("#/notebook", "Sổ tay", "book"),
    history: tab("#/history", "Lịch sử", "history"),
    badges: tab("#/badges", "Huy hiệu", "award"),
    settings: el("a", { class: "icon-link", href: "#/settings", "aria-label": "Cài đặt" }, [
      lineIcon("settings", 20),
    ]),
  };
  const learnButton = el(
    "button",
    { class: "learn-fab", type: "button", "aria-label": "Học ngay", "data-testid": "learn-now" },
    [lineIcon("mic", 26), el("span", { class: "learn-label", text: "Học" })],
  );
  const profileFace = el("span", { class: "face small", "aria-hidden": "true" });
  const profileName = el("span", { class: "profile-label" });
  const profileButton = el(
    "button",
    { class: "rail-profile", type: "button", title: "Đổi hồ sơ", "data-testid": "switch-profile" },
    [profileFace, profileName],
  );
  const railXp = el("a", {
    class: "top-chips",
    href: "#/badges",
    "aria-label": "Chuỗi ngày và thanh XP",
  });
  const walletChip = el("a", {
    class: "stat-chip sun wallet-chip",
    href: "#/wallet",
    "data-testid": "wallet-chip",
  });
  walletChip.hidden = true;
  const rail = el("nav", { class: "rail", "aria-label": "Điều hướng" }, [
    links.home,
    links.roadmap,
    learnButton,
    links.notebook,
    links.history,
    links.badges,
  ]);
  links.badges.classList.add("wide-only"); // on phones the level chip leads to the badges
  const topbar = el("header", { class: "topbar" }, [
    brand(),
    rail,
    el("div", { class: "top-right" }, [
      walletChip,
      railXp,
      themeButton(),
      links.settings,
      profileButton,
    ]),
  ]);
  const toast = el("div", { class: "toast", role: "status", "data-testid": "toast" });
  toast.hidden = true;
  const banner = el("div", { class: "banner", role: "alert", "data-testid": "offline" });
  banner.hidden = true;
  const supportText = el("span", { class: "support-text" });
  const supportExit = el("button", {
    class: "support-exit",
    type: "button",
    "data-testid": "support-exit",
  });
  supportExit.append(lineIcon("close", 16), el("span", { text: "Thoát" }));
  const supportBar = el("div", { class: "support-bar", role: "status", "data-testid": "support" }, [
    lineIcon("user", 18),
    supportText,
    supportExit,
  ]);
  supportBar.hidden = true;
  const page = el("section", { class: "page", "data-testid": "page" });
  const root = el("div", { class: "shell" }, [
    topbar,
    el("div", { class: "stage" }, [supportBar, banner, page, call]),
    toast,
  ]);
  for (const a of Object.values(links)) {
    a.addEventListener("click", (event) => {
      if (a.getAttribute("aria-disabled") === "true") event.preventDefault();
    });
  }
  return {
    root,
    page,
    call,
    rail,
    links,
    learnButton,
    profileButton,
    profileFace,
    profileName,
    railXp,
    walletChip,
    toast,
    banner,
    supportBar,
    supportText,
    supportExit,
  };
}

/** A chip in the top bar; `unit` is dropped on narrow phones ("20 000 credit" → "20 000"). */
function chip(
  icon: LineIcon | Node,
  text: string,
  tone: string,
  label: string,
  unit = "",
): HTMLElement {
  return el("span", { class: `stat-chip ${tone}`, title: label, "aria-label": label }, [
    typeof icon === "string" ? lineIcon(icon, 16) : icon,
    el("span", { class: "chip-text" }, [
      el("span", { text }),
      ...(unit ? [el("span", { class: "chip-unit", text: unit })] : []),
    ]),
  ]);
}

export function renderShell(ui: ShellElements, vm: ShellView): void {
  const onCall = vm.route === "lesson";
  ui.root.dataset.route = vm.route;
  ui.root.dataset.lesson = vm.lessonActive ? "active" : "idle";
  ui.call.hidden = !onCall;
  ui.page.hidden = onCall;
  const active = activeLink(vm.route);
  for (const [name, a] of Object.entries(ui.links)) {
    a.classList.toggle("active", name === active);
    a.setAttribute("aria-disabled", String(vm.lessonActive));
    if (name === active) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  ui.learnButton.disabled = vm.lessonActive;
  ui.profileButton.disabled = vm.lessonActive;
  ui.profileButton.hidden = vm.profileName === null;
  ui.profileFace.textContent = vm.profileInitial;
  ui.profileFace.style.setProperty("--hue", String(vm.profileHue));
  ui.profileName.textContent = vm.profileName ?? "";
  const chips =
    vm.xp && vm.profileName !== null
      ? [
          chip("flame", `${vm.xp.streakDays}`, "coral", `Chuỗi ${vm.xp.streakDays} ngày`, " ngày"),
          chip(dragonArt(vm.xp.stage, 22), vm.xp.chipText, "sun", vm.xp.title),
        ]
      : [];
  ui.railXp.replaceChildren(...chips);
  paintWallet(ui.walletChip, vm.profileName === null ? null : (vm.balance ?? null));
  const support = vm.support ?? null;
  ui.supportBar.hidden = support === null;
  if (support === null) delete ui.root.dataset.support;
  else ui.root.dataset.support = "on";
  const said = support === null ? "" : `Đang xem hồ sơ của ${support} để hỗ trợ · chỉ xem`;
  if (ui.supportText.textContent !== said) ui.supportText.textContent = said;
}

function paintWallet(chip: HTMLAnchorElement, balance: number | null): void {
  chip.hidden = balance === null;
  if (balance === null) return;
  const text = `${credit(balance)} credit`;
  chip.title = `≈ ${vnd(balance)}`;
  chip.setAttribute("aria-label", `Ví: ${text}, khoảng ${vnd(balance)}`);
  chip.replaceChildren(
    el("span", { class: "chip-text" }, [el("span", { text: credit(balance) })]),
    coin(16),
  );
}
