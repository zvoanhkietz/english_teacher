/**
 * REST client. Every response is the server's envelope {success, data, error, meta}; data is
 * checked with zod before the app sees it (the network is a system boundary).
 */
import { z } from "zod";
import { LOCAL_ME, type Me, meSchema, SESSION_EXPIRED } from "./account-schema";
import {
  type Digest,
  digestSchema,
  liveSchema,
  type Overview,
  overviewSchema,
  type Rating,
  type RatingScale,
  ratingScaleSchema,
  ratingSchema,
  type Status,
} from "./admin-schemas";
import {
  type Course,
  type CourseChoice,
  type Courses,
  courseSchema,
  coursesSchema,
  type Quote,
  quoteSchema,
  type Wallet,
  walletSchema,
} from "./course-schemas";
import {
  type Checkin,
  checkinSchema,
  type ExamKind,
  type Exams,
  examsSchema,
  type FreeTalk,
  freeTalkSchema,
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
export const NOTEBOOK_PAGE = 20;
export const LEDGER_PAGE = 20;
export const WALLET_PAGE = 20;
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
  /** The login in front of the app (Cloudflare Access) ran out: the page must be reloaded. */
  readonly onSessionExpired?: () => void;
}

interface Reply {
  readonly data: unknown;
  readonly meta: unknown;
}

export class ApiClient {
  private token: string | null = null;

  constructor(private readonly deps: ApiDeps) {}

  /** Who is signed in; an older server without this endpoint means "this Mac". */
  async me(): Promise<Me> {
    try {
      return meSchema.parse((await this.request("GET", "/api/me")).data);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return LOCAL_ME;
      throw error;
    }
  }

  async ratingScale(): Promise<RatingScale> {
    return ratingScaleSchema.parse((await this.request("GET", "/api/rating-scale")).data);
  }

  async rate(lessonId: string, stars: number, comment: string): Promise<Rating> {
    const body = { stars, comment: comment.slice(0, 1000) };
    return ratingSchema.parse(
      (await this.request("POST", `/api/lessons/${lessonId}/rating`, body)).data,
    );
  }

  async adminOverview(days: number): Promise<Overview> {
    return overviewSchema.parse(
      (await this.request("GET", `/api/admin/overview?days=${days}`)).data,
    );
  }

  /** Who is in a lesson with Emma right now (profile id -> since when). */
  async adminLive(): Promise<Readonly<Record<string, string>>> {
    return liveSchema.parse((await this.request("GET", "/api/admin/live")).data).live;
  }

  async adminSetStatus(itemId: number, status: Status): Promise<void> {
    await this.request("PATCH", `/api/admin/feedback/${itemId}`, { status });
  }

  /** Every note of a group at once. */
  async adminSetStatuses(itemIds: readonly number[], status: Status): Promise<void> {
    await this.request("PATCH", "/api/admin/feedback", { ids: itemIds, status });
  }

  /** Where one action of the latest digest stands; returns the digest. */
  async adminSetActionStatus(index: number, status: Status): Promise<Digest> {
    return digestSchema.parse(
      (await this.request("PATCH", `/api/admin/digest/actions/${index}`, { status })).data,
    );
  }

  /** Confirm (the note is done, by that commit) or dismiss what Claude suggested. */
  async adminAnswerSuggestion(itemId: number, accept: boolean): Promise<void> {
    await this.request("POST", `/api/admin/feedback/${itemId}/suggestion`, { accept });
  }

  async adminDigest(days: number): Promise<Digest> {
    return digestSchema.parse((await this.request("POST", `/api/admin/digest?days=${days}`)).data);
  }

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

  /** The first `limit` mistakes and words ("Xem thêm" asks again with a bigger limit). */
  async notebook(profileId: string, limit = NOTEBOOK_PAGE): Promise<Notebook> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/notebook?limit=${limit}`);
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
  /** The rules of one kind of mission, or of that exact mission (an exam has its own). */
  async rules(profileId: string, type: string, missionId?: string): Promise<Rules> {
    const query = missionId
      ? `mission=${encodeURIComponent(missionId)}`
      : `type=${encodeURIComponent(type)}`;
    const path = `/api/profiles/${profileId}/rules?${query}`;
    return rulesSchema.parse((await this.request("GET", path)).data);
  }

  async exams(profileId: string): Promise<Exams> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/exams`);
    return examsSchema.parse(reply.data);
  }

  /** Open an exam as a mission to start a lesson with. */
  async openExam(profileId: string, kind: ExamKind): Promise<Mission> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/exams`, { kind });
    return missionSchema.parse(reply.data);
  }

  async wallet(profileId: string, before?: number): Promise<Wallet> {
    const query =
      before === undefined ? `limit=${WALLET_PAGE}` : `limit=${WALLET_PAGE}&before=${before}`;
    const reply = await this.request("GET", `/api/profiles/${profileId}/wallet?${query}`);
    return walletSchema.parse(reply.data);
  }

  /** What a course would cost, before paying for it. */
  async quote(profileId: string, choice: CourseChoice): Promise<Quote> {
    const q = `goal=${choice.goalCefr}&months=${choice.months}&days=${choice.daysPerWeek}`;
    const reply = await this.request("GET", `/api/profiles/${profileId}/course/quote?${q}`);
    return quoteSchema.parse(reply.data);
  }

  /** The running course and the settled ones before it. */
  async courses(profileId: string): Promise<Courses> {
    const reply = await this.request("GET", `/api/profiles/${profileId}/course`);
    return coursesSchema.parse(reply.data);
  }

  /** Pay the tuition from the wallet and start the course. */
  async startCourse(profileId: string, choice: CourseChoice): Promise<Course> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/course`, choice);
    return courseSchema.parse(reply.data);
  }

  /** More time, once (up to a month past the end), for 10% of the tuition. */
  async extendCourse(profileId: string, until: string): Promise<Course> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/course/extend`, {
      until,
    });
    return courseSchema.parse(reply.data);
  }

  /** The final exam as a mission to start a lesson with. */
  async courseExam(profileId: string): Promise<Mission> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/course/exam`);
    return missionSchema.parse(reply.data);
  }

  /** Give the course up: it is settled now, nothing is refunded. */
  async abandonCourse(profileId: string): Promise<Course> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/course/abandon`);
    return courseSchema.parse(reply.data);
  }

  /** More free talk for today, paid from the wallet; returns today's free talk after it. */
  async buyFreeTalk(profileId: string): Promise<FreeTalk> {
    const reply = await this.request("POST", `/api/profiles/${profileId}/free-talk/extra`);
    return freeTalkSchema.parse(reply.data);
  }

  /** The game with `limit` ledger lines after the `offset` newest ones. */
  async game(profileId: string, limit = LEDGER_PAGE, offset = 0): Promise<Game> {
    const query = `?limit=${limit}&offset=${offset}`;
    const reply = await this.request("GET", `/api/profiles/${profileId}/game${query}`);
    return gameSchema.parse(reply.data);
  }

  /** A word or sentence read aloud with Emma's English voice (WAV). */
  async speak(text: string): Promise<Blob> {
    this.token ??= await this.deps.fetchToken();
    const path = `/api/speak?text=${encodeURIComponent(text)}`;
    const res = await this.deps.fetch(path, {
      method: "GET",
      headers: { [TOKEN_HEADER]: this.token },
    });
    if (!res.ok) throw new ApiError("speak_failed", GENERIC_ERROR, res.status);
    return res.blob();
  }

  /** Opening the app: last week is closed once; a week short of the commitment costs XP. */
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
    // a login that ran out answers with a redirect to the login page: never follow it
    const init: RequestInit = { method, headers, redirect: "manual" };
    if (body !== undefined) init.body = JSON.stringify(body);
    const res = await this.deps.fetch(path, init);
    if (res.status === 403 && retry) {
      this.token = null; // the server restarted: its token changed
      return this.request(method, path, body, false);
    }
    if (res.type === "opaqueredirect" || res.status === 403) {
      this.deps.onSessionExpired?.();
      throw new ApiError("session_expired", SESSION_EXPIRED, res.status || 401);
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
