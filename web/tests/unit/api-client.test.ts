import { describe, expect, it, vi } from "vitest";
import { ApiClient, ApiError } from "../../src/api/client";

const profile = {
  id: "p1",
  name: "Kiet",
  kind: "adult",
  occupation: "",
  interests: "",
  dailyGoalMin: 10,
  cefr: null,
  createdAt: "2026-12-01T00:00:00+00:00",
  keepAudio: false,
  goalCefr: null,
  goalMonths: 4,
  commitDays: 4,
};
const lesson = {
  id: "l1",
  profileId: "p1",
  startedAt: "2026-12-01T10:00:00+00:00",
  endedAt: null,
  durationS: 120,
  status: "recorded",
  learnerTurns: 4,
  learnerSeconds: 50,
  recap: "",
  cefr: null,
};

const reply = (status: number, body: unknown): Response =>
  ({ status, ok: status >= 200 && status < 300, json: async () => body }) as unknown as Response;
const ok = (data: unknown, meta: unknown = null) =>
  reply(200, { success: true, data, error: null, meta });

function client(...responses: Response[]) {
  const fetch = vi.fn(async (_url: string, _init: RequestInit) => responses.shift() as Response);
  const fetchToken = vi.fn(async () => `tok${fetchToken.mock.calls.length}`);
  return { api: new ApiClient({ fetch, fetchToken }), fetch, fetchToken };
}

describe("ApiClient", () => {
  it("sends the token and unwraps the envelope", async () => {
    const { api, fetch } = client(ok([profile]), ok(profile));
    expect(await api.listProfiles()).toEqual([profile]);
    const [url, init] = fetch.mock.calls[0] ?? [];
    expect(url).toBe("/api/profiles");
    const headers = (init?.headers ?? {}) as Record<string, string>;
    expect(headers["X-Tutor-Token"]).toBe("tok1");
    const input = { name: "Kiet", kind: "adult", occupation: "", interests: "", dailyGoalMin: 10 };
    await api.createProfile(input as never);
    const post = fetch.mock.calls[1]?.[1];
    expect(post?.method).toBe("POST");
    expect(JSON.parse(String(post?.body))).toEqual(input);
  });

  it("reads history pages, the home screen and a lesson", async () => {
    const meta = { total: 1, page: 1, limit: 20 };
    const detail = { lesson, turns: [], mistakes: [] };
    const home = { profile, recentLessons: [lesson], totalLessons: 1 };
    const { api, fetch } = client(ok([lesson], meta), ok(home), ok(detail), ok(profile), ok(null));
    expect(await api.lessons("p1", 1, 20)).toEqual({
      items: [
        {
          ...lesson,
          overall: null,
          speaking: null,
          listening: null,
          summaryVi: null,
          focusVi: [],
          parts: {},
        },
      ],
      meta,
    });
    expect(fetch.mock.calls[0]?.[0]).toBe("/api/profiles/p1/lessons?page=1&limit=20");
    expect((await api.home("p1")).totalLessons).toBe(1);
    expect((await api.lesson("l1")).lesson.id).toBe("l1");
    expect((await api.updateProfile("p1", { name: "K" })).id).toBe("p1");
    await expect(api.deleteProfile("p1")).resolves.toBeUndefined();
  });

  it("turns error envelopes into ApiError with the Vietnamese message", async () => {
    const body = {
      success: false,
      data: null,
      error: { code: "not_found", messageVi: "Không thấy" },
      meta: null,
    };
    const { api } = client(reply(404, body));
    const err = await api.home("ghost").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ code: "not_found", messageVi: "Không thấy", status: 404 });
  });

  it("fetches a fresh token once when the server forgot the old one", async () => {
    const forbidden = {
      success: false,
      data: null,
      error: { code: "forbidden", messageVi: "x" },
      meta: null,
    };
    const { api, fetchToken } = client(reply(403, forbidden), ok([profile]));
    expect(await api.listProfiles()).toEqual([profile]);
    expect(fetchToken).toHaveBeenCalledTimes(2);
    const again = client(reply(403, forbidden), reply(403, forbidden));
    await expect(again.api.listProfiles()).rejects.toMatchObject({ code: "session_expired" });
  });

  it("rejects responses that are not the envelope or not the expected shape", async () => {
    const { api } = client(reply(200, "<html>"), ok([{ id: 1 }]));
    await expect(api.listProfiles()).rejects.toMatchObject({ code: "bad_response" });
    await expect(api.listProfiles()).rejects.toThrow();
  });
});
