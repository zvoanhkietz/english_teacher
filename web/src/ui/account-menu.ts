/**
 * The menu behind the avatar in the top bar: who is signed in (the Cloudflare login), switch
 * profile, settings, light/dark, and log out. On phones the top bar has no room for the theme
 * and settings icons, so they live here.
 */
import { type Me, safeLogoutUrl } from "../api/account-schema";
import { accountLine } from "../state/account";
import { el } from "./dom";
import { type LineIcon, lineIcon } from "./icons";
import { themeButton } from "./theme";

export interface AccountMenuDeps {
  /** Go to a page of the app (a hash such as "#/settings"). */
  readonly go: (hash: string) => void;
  /** Leave for the login's log-out page. */
  readonly leave: (url: string) => void;
  readonly confirm: (text: string) => boolean;
  /** What to show, read each time the menu opens. */
  readonly view: () => AccountMenuView;
}

export interface AccountMenuView {
  readonly profileName: string | null;
  readonly accountText: string;
  readonly logoutUrl: string | null;
  readonly isAdmin: boolean;
}

/** The build that is running (set by vite.config.ts; "dev" in tests and development). */
export function appVersion(): string {
  return typeof __APP_VERSION__ === "string" ? __APP_VERSION__ : "dev";
}

export function accountMenuView(me: Me, profileName: string | null): AccountMenuView {
  return {
    profileName,
    accountText: accountLine(me) ?? "Trên máy này (không cần đăng nhập)",
    logoutUrl: safeLogoutUrl(me.logoutUrl),
    isAdmin: me.isAdmin,
  };
}

export const LOGOUT_CONFIRM =
  "Đăng xuất khỏi tài khoản này? Lần sau mở app sẽ cần đăng nhập lại bằng email.";

function item(icon: LineIcon, text: string, testid: string): HTMLButtonElement {
  return el(
    "button",
    { class: "menu-item", type: "button", role: "menuitem", "data-testid": testid },
    [lineIcon(icon, 18), el("span", { text })],
  );
}

function themeRow(): HTMLElement {
  return el("div", { class: "menu-item theme-row", role: "none" }, [
    el("span", { class: "menu-text", text: "Nền sáng / tối" }),
    themeButton(),
  ]);
}

export class AccountMenu {
  readonly panel: HTMLElement;

  constructor(
    private readonly button: HTMLButtonElement,
    private readonly deps: AccountMenuDeps,
  ) {
    this.panel = el("div", { class: "account-menu", role: "menu", "data-testid": "account-menu" });
    this.panel.hidden = true;
    button.setAttribute("aria-haspopup", "menu");
    button.setAttribute("aria-expanded", "false");
    button.after(this.panel);
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      this.toggle(this.panel.hidden);
    });
    document.addEventListener("click", (event) => {
      if (!this.panel.hidden && !this.panel.contains(event.target as Node)) this.toggle(false);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !this.panel.hidden) {
        this.toggle(false);
        this.button.focus();
      }
    });
  }

  toggle(open: boolean): void {
    if (open) this.fill();
    this.panel.hidden = !open;
    this.button.setAttribute("aria-expanded", String(open));
  }

  private go(hash: string): void {
    this.toggle(false);
    this.deps.go(hash);
  }

  private fill(): void {
    const v = this.deps.view();
    const rows: HTMLElement[] = [
      el("div", { class: "menu-head" }, [
        el("strong", { class: "menu-name", text: v.profileName ?? "" }),
        el("span", {
          class: "menu-account muted",
          "data-testid": "account-email",
          text: v.accountText,
        }),
      ]),
    ];
    const profiles = item("user", "Đổi hồ sơ", "menu-profiles");
    profiles.addEventListener("click", () => this.go("#/profiles"));
    const settings = item("settings", "Cài đặt", "menu-settings");
    settings.addEventListener("click", () => this.go("#/settings"));
    rows.push(profiles, settings);
    if (v.isAdmin) {
      const admin = item("chart", "Quản trị", "menu-admin");
      admin.addEventListener("click", () => this.go("#/admin"));
      rows.push(admin);
    }
    rows.push(themeRow());
    const url = v.logoutUrl;
    if (url) {
      const out = item("logout", "Đăng xuất", "logout");
      out.classList.add("danger");
      out.addEventListener("click", () => {
        if (this.deps.confirm(LOGOUT_CONFIRM)) this.deps.leave(url);
      });
      rows.push(out);
    }
    rows.push(el("p", { class: "menu-version muted", text: `Phiên bản ${appVersion()}` }));
    this.panel.replaceChildren(...rows);
  }
}
