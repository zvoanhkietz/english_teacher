/** Shapes returned by the REST API (mirror of server/src/tutor/api/schemas.py). */
import { z } from "zod";

export const profileSchema = z.object({
  id: z.string(),
  name: z.string(),
  kind: z.enum(["adult", "child"]),
  occupation: z.string(),
  interests: z.string(),
  dailyGoalMin: z.number(),
  cefr: z.string().nullable(),
  createdAt: z.string(),
  keepAudio: z.boolean().default(false),
  goalCefr: z.string().nullable().default(null),
  goalMonths: z.number().default(4),
});
export type Profile = z.infer<typeof profileSchema>;

export const lessonSchema = z.object({
  id: z.string(),
  profileId: z.string(),
  startedAt: z.string(),
  endedAt: z.string().nullable(),
  durationS: z.number(),
  status: z.enum(["active", "recorded", "evaluated", "skipped", "failed"]),
  learnerTurns: z.number(),
  learnerSeconds: z.number(),
  recap: z.string(),
  cefr: z.string().nullable(),
  overall: z.number().nullable().default(null),
  speaking: z.number().nullable().default(null),
  listening: z.number().nullable().default(null),
  summaryVi: z.string().nullable().default(null),
  focusVi: z.array(z.string()).default([]),
});
export type Lesson = z.infer<typeof lessonSchema>;

export const missionSchema = z.object({
  id: z.string(),
  type: z.string(),
  skillId: z.string(),
  skillTitleVi: z.string(),
  titleEn: z.string(),
  titleVi: z.string(),
  whyVi: z.string(),
  source: z.string(),
  status: z.string(),
});
export type Mission = z.infer<typeof missionSchema>;

export const gameSummarySchema = z.object({
  level: z.number(),
  xp: z.number(),
  xpNeeded: z.number(),
  streak: z.number(),
  bestStreak: z.number(),
});
export type GameSummary = z.infer<typeof gameSummarySchema>;

export const ledgerSchema = z.object({
  lessonId: z.string().nullable(),
  reason: z.string(),
  detail: z.string(),
  delta: z.number(),
  applied: z.number(),
  levelAfter: z.number(),
  xpAfter: z.number(),
  at: z.string(),
});
export type LedgerEntry = z.infer<typeof ledgerSchema>;

export const badgeSchema = z.object({
  id: z.string(),
  titleVi: z.string(),
  descriptionVi: z.string(),
  icon: z.string(),
  earnedAt: z.string().nullable(),
});
export type Badge = z.infer<typeof badgeSchema>;

export const gameSchema = z.object({
  summary: gameSummarySchema,
  badges: z.array(badgeSchema),
  ledger: z.array(ledgerSchema),
});
export type Game = z.infer<typeof gameSchema>;

export const checkinSchema = z.object({
  changes: z.array(ledgerSchema),
  game: gameSummarySchema,
});
export type Checkin = z.infer<typeof checkinSchema>;

export const homeSchema = z.object({
  profile: profileSchema,
  recentLessons: z.array(lessonSchema),
  totalLessons: z.number(),
  suggestions: z.array(missionSchema).default([]),
  game: gameSummarySchema.nullable().default(null),
  triangle: z
    .object({
      speaking: z.number(),
      listening: z.number(),
      vocabulary: z.number().nullable(),
      lessons: z.number(),
    })
    .nullable()
    .default(null),
  activity: z.array(z.object({ day: z.string(), minutes: z.number() })).default([]),
  weekXp: z.number().default(0),
  roadmap: z
    .object({ level: z.string(), mastered: z.number(), total: z.number() })
    .nullable()
    .default(null),
  goal: z
    .object({
      target: z.string(),
      deadline: z.string(),
      weeksLeft: z.number(),
      skillsDone: z.number(),
      skillsTotal: z.number(),
      percent: z.number(),
      lessonsPerWeek: z.number(),
      onTrack: z.boolean(),
      achieved: z.boolean(),
      overdue: z.boolean(),
    })
    .nullable()
    .default(null),
});

export const roadmapSchema = z.object({
  current: z.string(),
  levels: z.array(
    z.object({
      level: z.string(),
      state: z.enum(["locked", "open", "done"]),
      mastered: z.number(),
      skills: z.array(
        z.object({
          id: z.string(),
          missionTypes: z.array(z.string()).default([]),
          strand: z.enum(["speak", "listen"]),
          titleVi: z.string(),
          canDoEn: z.string(),
          mastery: z.number(),
          ratings: z.number(),
          mastered: z.boolean(),
        }),
      ),
    }),
  ),
});
export type Roadmap = z.infer<typeof roadmapSchema>;
export type Home = z.infer<typeof homeSchema>;

/** What the server measured (snake_case, as stored). Unknown keys are kept out. */
export const metricsSchema = z.object({
  duration_s: z.number().default(0),
  learner_turns: z.number().default(0),
  learner_seconds: z.number().default(0),
  words: z.number().default(0),
  wpm: z.number().nullable().default(null),
  mean_turn_words: z.number().nullable().default(null),
  longest_turn_words: z.number().default(0),
  clarity: z.number().nullable().default(null),
  median_latency_ms: z.number().nullable().default(null),
  talk_share: z.number().nullable().default(null),
  hints: z.number().default(0),
  vi_turns: z.number().default(0),
  repeat_requests: z.number().default(0),
});
export type Metrics = z.infer<typeof metricsSchema>;

const texts = z.array(z.string()).catch([]);

/** Claude's report. Written by a model: every field has a safe fallback. */
export const aiReportSchema = z.object({
  cefr: z.string().catch(""),
  summary_vi: z.string().catch(""),
  strengths_vi: texts,
  focus_vi: texts,
  new_words: z.array(z.object({ en: z.string(), vi: z.string().catch("") })).catch([]),
  mission_done: z.boolean().nullable().catch(null).default(null),
});
export type AiReport = z.infer<typeof aiReportSchema>;

export const rulesSchema = z.object({
  type: z.string(),
  scored: z.boolean(),
  howTo: z.array(z.string()),
  xp: z.array(z.object({ text: z.string(), delta: z.string() })),
  note: z.string(),
});
export type Rules = z.infer<typeof rulesSchema>;

export const roundSchema = z.object({
  kind: z.string(),
  item: z.string(),
  points: z.number(),
  max_points: z.number(),
  said: z.string().catch(""),
  meaning_vi: z.string().catch(""),
  hints: z.number().catch(0),
  solved: z.boolean().catch(true),
  percent: z.number().nullable().catch(null),
});

export const reportSchema = z.object({
  // a challenge played in a lesson too short to grade has a challenge but no scores
  scores: z
    .object({
      overall: z.number(),
      speaking: z.number(),
      listening: z.number(),
      parts: z.record(z.string(), z.number()),
      partial: z.boolean(),
    })
    .nullable()
    .catch(null)
    .default(null),
  ai: aiReportSchema.nullable().catch(null),
  recurring: z.number().catch(0),
  challenge: z
    .object({
      score: z.number(),
      rounds: z.number(),
      passed: z.boolean(),
      items: z.array(roundSchema).catch([]),
    })
    .nullable()
    .catch(null)
    .default(null),
});
export type Report = z.infer<typeof reportSchema>;

export const lessonDetailSchema = z.object({
  lesson: lessonSchema,
  turns: z.array(
    z.object({
      seq: z.number(),
      who: z.enum(["learner", "teacher"]),
      lang: z.string(),
      text: z.string(),
      interrupted: z.boolean(),
    }),
  ),
  mistakes: z.array(
    z.object({ kind: z.string(), said: z.string(), better: z.string(), whyVi: z.string() }),
  ),
  metrics: metricsSchema.nullable().catch(null).default(null),
  report: reportSchema.nullable().catch(null).default(null),
  mission: missionSchema.nullable().catch(null).default(null),
  xp: z.array(ledgerSchema).catch([]).default([]),
  badges: z.array(badgeSchema).catch([]).default([]),
});
export type LessonDetail = z.infer<typeof lessonDetailSchema>;

export const trendPointSchema = z.object({
  lessonId: z.string(),
  startedAt: z.string(),
  overall: z.number(),
  speaking: z.number().nullable(),
  listening: z.number().nullable(),
});
export type TrendPoint = z.infer<typeof trendPointSchema>;

export const notebookSchema = z.object({
  mistakes: z.array(
    z.object({
      kind: z.string(),
      said: z.string(),
      better: z.string(),
      whyVi: z.string(),
      count: z.number(),
      lastAt: z.string(),
    }),
  ),
  words: z.array(z.object({ en: z.string(), vi: z.string(), count: z.number() })),
});
export type Notebook = z.infer<typeof notebookSchema>;

export const pageMetaSchema = z.object({ total: z.number(), page: z.number(), limit: z.number() });
export type PageMeta = z.infer<typeof pageMetaSchema>;

export interface ProfileInput {
  readonly name: string;
  readonly kind: "adult" | "child";
  readonly occupation: string;
  readonly interests: string;
  readonly dailyGoalMin: number;
  readonly keepAudio?: boolean;
  readonly goalCefr?: string | null;
  readonly goalMonths?: number;
}
