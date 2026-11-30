import { describe, expect, it } from "vitest";
import { parseRoute, type Route, routeHref } from "../../src/router";
import { loadProfileId, saveProfileId } from "../../src/state/session";

describe("router", () => {
  it("round-trips every route through its hash", () => {
    const routes: Route[] = [
      { name: "profiles" },
      { name: "home" },
      { name: "lesson" },
      { name: "history" },
      { name: "lessonDetail", id: "abc123" },
    ];
    for (const route of routes) expect(parseRoute(routeHref(route))).toEqual(route);
  });

  it("falls back to home for unknown or malformed hashes", () => {
    expect(parseRoute("")).toEqual({ name: "home" });
    expect(parseRoute("#/nope")).toEqual({ name: "home" });
    expect(parseRoute("#/history/<script>")).toEqual({ name: "history" });
    expect(parseRoute("#history/id_1-x")).toEqual({ name: "lessonDetail", id: "id_1-x" });
  });
});

describe("current profile", () => {
  const storage = (): Storage => {
    const map = new Map<string, string>();
    return {
      getItem: (k: string) => map.get(k) ?? null,
      setItem: (k: string, v: string) => map.set(k, v),
      removeItem: (k: string) => map.delete(k),
    } as unknown as Storage;
  };

  it("remembers and forgets the chosen profile", () => {
    const s = storage();
    expect(loadProfileId(s)).toBeNull();
    saveProfileId(s, "p1");
    expect(loadProfileId(s)).toBe("p1");
    saveProfileId(s, null);
    expect(loadProfileId(s)).toBeNull();
  });

  it("ignores garbage and broken storage", () => {
    const s = storage();
    s.setItem("emma.profile.v1", "<img>");
    expect(loadProfileId(s)).toBeNull();
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
      removeItem: () => {
        throw new Error("blocked");
      },
    } as unknown as Storage;
    expect(loadProfileId(broken)).toBeNull();
    expect(() => saveProfileId(broken, "p1")).not.toThrow();
    expect(() => saveProfileId(broken, null)).not.toThrow();
    expect(loadProfileId(null)).toBeNull();
  });
});
