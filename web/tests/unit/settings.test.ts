import { describe, expect, it, vi } from "vitest";
import type { Profile } from "../../src/api/schemas";
import { canDelete, exportFileName, renderSettings, settingsView } from "../../src/pages/settings";
import { ConnectionBanner, OFFLINE_TEXT, paintBanner } from "../../src/ui/connection";
import { el } from "../../src/ui/dom";
import { buildShell } from "../../src/ui/shell";

const kiet: Profile = {
  id: "abcdef123456",
  name: "Kiệt",
  kind: "adult",
  occupation: "engineer",
  interests: "",
  dailyGoalMin: 15,
  cefr: "B1",
  createdAt: "",
  keepAudio: false,
  goalCefr: null,
  goalMonths: 4,
  commitDays: 5,
};

describe("settings", () => {
  it("asks for the name before deleting, ignoring case and spaces", () => {
    expect(canDelete("  KIỆT ", "Kiệt")).toBe(true);
    expect(canDelete("Kiet", "Kiệt")).toBe(false);
    expect(canDelete("  ", "  ")).toBe(false);
    expect(exportFileName(kiet, new Date(2026, 0, 5))).toBe("emma-abcdef12-20260105.json");
  });

  it("fills the form from the profile and rejects an empty name", () => {
    const root = document.createElement("div");
    const on = { onSave: vi.fn(), onExport: vi.fn(), onDelete: vi.fn(), onRetry: vi.fn() };
    renderSettings(root, settingsView({ ...kiet, commitDays: 4 }, null), on);
    const form = root.querySelector("form") as HTMLFormElement;
    const name = form.querySelector("input[name=name]") as HTMLInputElement;
    expect(name.value).toBe("Kiệt");
    expect((form.querySelector("select") as HTMLSelectElement).value).toBe("adult");
    // the commitment: how many days a week, and what a short week costs
    const days = form.querySelector("[data-testid=commit-days]") as HTMLSelectElement;
    expect(days.value).toBe("4");
    expect([...days.options].map((o) => o.value)).toEqual(["3", "4", "5", "6", "7"]);
    expect(form.textContent).toContain("−40 cho mỗi ngày thiếu và −100");
    days.value = "6";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    expect(on.onSave).toHaveBeenCalledWith(
      expect.objectContaining({ commitDays: 6, name: "Kiệt" }),
    );
    on.onSave.mockClear();
    name.value = " ";
    form.dispatchEvent(new Event("submit", { cancelable: true }));
    expect(on.onSave).not.toHaveBeenCalled();
    expect(root.querySelector(".form-error")?.textContent).toContain("nhập tên");
    renderSettings(root, settingsView(null, null), on);
    expect(root.textContent).toContain("Đang tải");
    renderSettings(root, settingsView(null, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
  });

  it("the offline strip appears only after a connection was lost for a while", () => {
    const shell = buildShell(el("main"));
    const pending: Array<() => void> = [];
    const timers = { set: (run: () => void) => pending.push(run), clear: () => undefined };
    const banner = new ConnectionBanner((state) => paintBanner(shell.banner, state), timers);
    banner.update(false);
    expect(pending).toHaveLength(0); // still starting up: nothing to say
    banner.update(true);
    banner.update(false);
    expect(shell.banner.hidden).toBe(true); // a short drop is not shown
    pending.shift()?.();
    expect(shell.banner.hidden).toBe(false);
    expect(shell.banner.textContent).toBe(OFFLINE_TEXT);
  });
});
