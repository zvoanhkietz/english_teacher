/**
 * REST client. Every response is the server's envelope {success, data, error, meta}; data is
 * checked with zod before the app sees it (the network is a system boundary).
 */
import { z } from "zod";
import {
  type Checkin,
  checkinSchema,
  type Game,
  gameSchema,
  type Home,
  homeSchema,
  type Lesson,
  type LessonDetail,
  lessonDetailSchema,
  lessonSchema,
  type Mission,
  missionSchema,
  type Notebook,
  notebookSchema,
  type PageMeta,
  type Profile,
  type ProfileInput,
  pageMetaSchema,
  profileSchema,
  type Roadmap,
  type Rules,
  roadmapSchema,
  rulesSchema,
  type TrendPoint,
  trendPointSchema,
} from "./schemas";

const TOKEN_HEADER = "X-Tutor-Token";
const GENERIC_ERROR = "Không tải được dữ liệu. Bạn thử lại nhé.";

const envelope = z.object({
  success: z.boolean(),
  data: z.unknown(),
  error: z.object({ code: z.string(), messageVi: z.string() }).nullable(),
  meta: z.unknown(),
});

export class ApiError extends Error {
  constructor(
    readonly code: string,
    readonly messageVi: string,
    readonly status: number,
  ) {
    super(`${code} (${status})`);
  }
}

export interface ApiDeps {
  readonly fetch: (url: string, init: RequestInit) => Promise<Response>;
  readonly fetchToken: () => Promise<string>;
}

interface Reply {
  readonly data: unknown;
  readonly meta: unknown;
}

export class ApiClient {
  private token: string | null = null;

  constructor(private readonly deps: ApiDeps) {}

  async listProfiles(): Promise<Profile[]> {
    return z.array(profileSchema).parse((await this.request("GET", "/api/profiles")).data);
  }

  async createProfile(input: ProfileInput): Promise<Profile> {
    return profileSchema.parse((await this.request("POST", "/api/profiles", input)).data);
  }

  async updateProfile(id: string, patch: Partial<ProfileInput>): Promise<Profile> {
    return profileSchema.parse((await this.request("PATCH", `/api/profiles/${id}`, patch)).data);
  }

  async deleteProfile(id: string): Promise<void> {
    await this.request("DELETE", `/api/profiles/${id}`);
  }

  async home(profileId: string): Promise<Home> {
    return homeSchema.parse((await this.request("GET", `/api/profiles/${profileId}/home`)).data);
  }

  async lessons(
    profileId: string,
    page: number,
    limit: number,
  ): Promise<{ items: Lesson[]; meta: PageMeta }> {
    const path = `/api/profiles/${profileId}/lessons?page=${page}&limit=${limit}`;
    const reply = await this.request("GET", path);
    return {
      items: z.array(lessonSchema).parse(reply.data),
      meta: pageMetaSchema.parse(reply.meta),
    };
  }

  async lesson(lessonId: string): Promise<LessonDetail> {
    return lessonDetailSchema.parse((await this.request("GET", `/api/lessons/${lessonId}`)).data);
  }

  /** Grade a waiting or failed lesson now ("Chấm lại"); takes as long as Claude does. */
  async evaluate(lessonId: string): Promise<LessonDetail> {
    const reply = await this.request("POST", `/api/lessons/${lessonId}/evaluate`);
    return lessonDetailSchema.parse(reply.data);
  }

  async roadmap(profileId: string): Promise<Roadmap> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/roadmap`);
    return roadmapSchema.parse(reply.data);
  }

  /** A mission to practise one roadmap skill. */
  async practice(profileId: string, skillId: string, type?: string): Promise<Mission> {
    const body = type ? { skillId, type } : { skillId };
    const reply = await this.request("POST", `/api/profiles/${profileId}/missions`, body);
    return missionSchema.parse(reply.data);
  }

  async notebook(profileId: string): Promise<Notebook> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/notebook`);
    return notebookSchema.parse(reply.data);
  }

  /** A lesson that reviews the notebook's words (a word game) or mistakes (quick questions). */
  async review(profileId: string, what: "words" | "mistakes"): Promise<Mission> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/missions`, {
      review: what,
    });
    return missionSchema.parse(reply.data);
  }

  async restoreMission(profileId: string, missionId: string): Promise<void> {
    await this.request("POST", `/api/profiles/${profileId}/missions/${missionId}/restore`);
  }

  async skipMission(profileId: string, missionId: string): Promise<void> {
    await this.request("POST", `/api/profiles/${profileId}/missions/${missionId}/skip`);
  }

  /** Everything stored about a learner, as the JSON text of a file to save. */
  async exportProfile(profileId: string): Promise<string> {
    this.token ??= await this.deps.fetchToken();
    const res = await this.deps.fetch(`/api/profiles/${profileId}/export`, {
      method: "GET",
      headers: { [TOKEN_HEADER]: this.token },
    });
    if (!res.ok) throw new ApiError("export_failed", GENERIC_ERROR, res.status);
    return res.text();
  }

  /** How a challenge is played and how XP is won and lost, before starting it. */
  async rules(profileId: string, type: string): Promise<Rules> {
    const path = `/api/profiles/${profileId}/rules?type=${encodeURIComponent(type)}`;
    return rulesSchema.parse((await this.request("GET", path)).data);
  }

  async game(profileId: string): Promise<Game> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/game`);
    return gameSchema.parse(reply.data);
  }

  /** Opening the app: days without a lesson cost XP once. */
  async checkin(profileId: string): Promise<Checkin> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/checkin`);
    return checkinSchema.parse(reply.data);
  }

  async trend(profileId: string): Promise<TrendPoint[]> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/trend`);
    return z.array(trendPointSchema).parse(reply.data);
  }

  private async request(
    method: string,
    path: string,
    body?: unknown,
    retry = true,
  ): Promise<Reply> {
    this.token ??= await this.deps.fetchToken();
    const headers: Record<string, string> = { [TOKEN_HEADER]: this.token };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const init: RequestInit = { method, headers };
    if (body !== undefined) init.body = JSON.stringify(body);
    const res = await this.deps.fetch(path, init);
    if (res.status === 403 && retry) {
      this.token = null; // the server restarted: its token changed
      return this.request(method, path, body, false);
    }
    const parsed = envelope.safeParse(await res.json().catch(() => null));
    if (!parsed.success) throw new ApiError("bad_response", GENERIC_ERROR, res.status);
    const { success, data, error, meta } = parsed.data;
    if (!success || !res.ok) {
      throw new ApiError(error?.code ?? "unknown", error?.messageVi ?? GENERIC_ERROR, res.status);
    }
    return { data, meta };
  }
}
