/** Shapes returned by the REST API (mirror of server/src/tutor/api/schemas.py). */
import { z } from "zod";
import { courseSchema } from "./course-schemas";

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
  /** Days a week the learner committed to; a week short of it costs XP. */
  commitDays: z.number().default(5),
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
  /** What the score is made of (fluency, accuracy, …), each 0..100. */
  parts: z.record(z.string(), z.number()).catch({}).default({}),
  /** The history list only: the mission it ran, how that went, the XP it moved. */
  missionTitleVi: z.string().nullable().optional(),
  missionType: z.string().nullable().optional(),
  exam: z.boolean().optional(),
  xp: z.number().nullable().optional(),
  outcome: z.enum(["passed", "complete", "failed", "abandoned"]).nullable().catch(null).optional(),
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
  /** suggested | active | done | failed | skipped */
  status: z.string(),
  /** drill | standard | long | maintenance | placement | checkpoint */
  kind: z.string().default(""),
  /** What it pays when passed. */
  xp: z.number().default(0),
  band: z.number().nullable().default(null),
  /** Set for the three missions of a day (ISO date). */
  dueOn: z.string().nullable().default(null),
  slot: z.number().nullable().default(null),
  targetSkill: z.string().default(""),
  /** How often it was played and not passed. */
  tries: z.number().default(0),
  /** Failed, with one more try left ("Làm lại"). */
  canRetry: z.boolean().default(false),
});
export type Mission = z.infer<typeof missionSchema>;

export const gameSummarySchema = z.object({
  /** The floor of the band's bar (1..floors), and XP into it. */
  level: z.number(),
  xp: z.number(),
  /** One floor of the bar. */
  xpNeeded: z.number(),
  /** The band whose XP bar is being filled ("B1"). */
  realm: z.string().default("A1"),
  floors: z.number().default(10),
  /** XP in the whole bar, and the whole bar. */
  bar: z.number().default(0),
  barNeeded: z.number().default(1),
  /** A full bar: the breakthrough waits for the skills (or is open). */
  full: z.boolean().default(false),
  /** XP kept past a full bar (at most 30% of it): carried into the next bar. */
  reserve: z.number().optional(),
  streak: z.number(),
  bestStreak: z.number(),
  totalXp: z.number().default(0),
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
  /** XP it pays, once, when earned */
  xp: z.number().optional().catch(undefined),
  /** A tiered badge: its family, tier (0 = Đồng), the tier's name and goal, the family's group */
  family: z.string().nullable().optional().catch(undefined),
  tier: z.number().nullable().optional().catch(undefined),
  tierName: z.string().nullable().optional().catch(undefined),
  goal: z.number().nullable().optional().catch(undefined),
  group: z.string().nullable().optional().catch(undefined),
});
export type Badge = z.infer<typeof badgeSchema>;

const pair = z.tuple([z.number(), z.number()]);

/** This week's quest: each pair is [done, needed]. */
export const questSchema = z.object({
  days: pair,
  missions: pair,
  minutes: pair,
  done: z.boolean(),
  reward: z.number().default(200),
  commitDays: z.number().default(5),
});
export type Quest = z.infer<typeof questSchema>;

export const gameSchema = z.object({
  summary: gameSummarySchema,
  badges: z.array(badgeSchema),
  ledger: z.array(ledgerSchema),
  quest: questSchema.nullable().catch(null).default(null),
  /** Each badge family's measure ("lessons": 23): how far the next tier is */
  progress: z.record(z.string(), z.number()).optional().catch(undefined),
});
export type Game = z.infer<typeof gameSchema>;

export const abilitySchema = z.object({
  skill: z.string(),
  points: z.number(),
  band: z.string(),
  measured: z.boolean(),
  declining: z.boolean().default(false),
  atGate: z.boolean().default(false),
  lost: z.number().default(0),
  lastEvidenceOn: z.string().nullable().default(null),
});
export type Ability = z.infer<typeof abilitySchema>;

export const checkinSchema = z.object({
  changes: z.array(ledgerSchema),
  game: gameSummarySchema,
  /** Skills that are sinking for lack of practice. */
  declining: z.array(abilitySchema).catch([]).default([]),
});
export type Checkin = z.infer<typeof checkinSchema>;

export const competencySchema = z.object({
  skills: z.array(abilitySchema),
  overall: z.number().nullable(),
  band: z.string().nullable(),
});
export type Competency = z.infer<typeof competencySchema>;

/** One skill on the way to the breakthrough: far enough into its band or not yet. */
export const skillReadySchema = z.object({
  skill: z.string(),
  points: z.number(),
  /** The points it needs (70 into the band). */
  needed: z.number(),
  measured: z.boolean(),
  ready: z.boolean(),
});
export type SkillReady = z.infer<typeof skillReadySchema>;

/** The breakthrough into the next band: a full XP bar and six skills far enough into the band. */
export const breakthroughSchema = z.object({
  toBand: z.string(),
  open: z.boolean(),
  xpFull: z.boolean(),
  /** Graded a level above the bar in recent lessons: open without the bar full. */
  ahead: z.boolean().catch(false).default(false),
  skillsReady: z.boolean(),
  skills: z.array(skillReadySchema).default([]),
  /** Set while waiting after a failed try (ISO date). */
  retryOn: z.string().nullable().default(null),
});
export type Breakthrough = z.infer<typeof breakthroughSchema>;

/** Exams the learner can take: the placement test, and the breakthrough (none at the top). */
/** Free talk today, in seconds (server learner/free_talk.py). */
export const freeTalkSchema = z.object({
  usedS: z.number(),
  leftS: z.number(),
  allowanceS: z.number(),
  dailyS: z.number(),
  extraMin: z.number(),
  extraPrice: z.number(),
});
export type FreeTalk = z.infer<typeof freeTalkSchema>;

/**
 * What the learner may do live (server learner/access.py): "enroll" (no course yet),
 * "placement" (the placement test first) or "open" (missions and free talk).
 */
export const accessSchema = z.object({
  stage: z.enum(["enroll", "placement", "open"]),
  freeTalk: freeTalkSchema,
});
export type Access = z.infer<typeof accessSchema>;

export const examsSchema = z.object({
  placement: z.boolean().default(false),
  breakthrough: breakthroughSchema.nullable().default(null),
});
export type Exams = z.infer<typeof examsSchema>;
export type ExamKind = "placement" | "breakthrough";

export const evidenceSchema = z.object({
  skill: z.string(),
  source: z.string(),
  detail: z.string().default(""),
  weight: z.number(),
  value: z.number(),
  before: z.number(),
  after: z.number(),
});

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
  competency: competencySchema.nullable().catch(null).default(null),
  quest: questSchema.nullable().catch(null).default(null),
  exams: examsSchema.nullable().catch(null).default(null),
  /** Credit in the wallet (1 credit = 1 000 đ); null from an older server. */
  balance: z.number().nullable().catch(null).default(null),
  /** The course that runs now. */
  course: courseSchema.nullable().catch(null).default(null),
  activity: z.array(z.object({ day: z.string(), minutes: z.number() })).default([]),
  weekXp: z.number().default(0),
  /** The last days, oldest first: XP won and lost, and the overall level (points) at its end. */
  progress: z
    .array(
      z.object({
        day: z.string(),
        gained: z.number(),
        lost: z.number(),
        level: z.number().nullable().default(null),
      }),
    )
    .catch([])
    .default([]),
  /** The newest lines of the XP book, and whether older ones are waiting ("Xem thêm"). */
  ledger: z.array(ledgerSchema).catch([]).default([]),
  ledgerMore: z.boolean().default(false),
  /** Mission and practice XP won today, and from where on the day pays nothing more. */
  dayXp: z.number().default(0),
  dayXpCap: z.number().default(400),
  /** What the learner may do live: enrol, take the placement test, or everything. */
  access: accessSchema.nullable().catch(null).default(null),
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
  // sentences Emma asked for, measured sound by sound (share of sounds right, 0..100)
  pron_sentences: z.number().optional(),
  pron_percent: z.number().nullable().optional(),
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
  /** Exam conditions apply: chat closed, no hints. */
  exam: z.boolean().default(false),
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
  /** The examiner's verdict after the lesson (it decides the points): right | partly | wrong. */
  checked: z.string().catch("").default(""),
});

/** The lesson's mission as it was judged (server: learner/criteria.py). */
export const missionResultSchema = z.object({
  type: z.string().catch(""),
  kind: z.string().catch(""),
  band: z.number().nullable().catch(null),
  stake: z.number().catch(0),
  passed: z.boolean(),
  score: z.number().catch(0),
  threshold: z.number().catch(0),
  excellent: z.boolean().catch(false),
  abandoned: z.boolean().catch(false),
  reduced: z.boolean().catch(false),
  /** Emma ran too few rounds: nothing counted, the mission is open again. */
  void: z.boolean().optional().catch(false),
  /** Played in full and close to the mark: half the XP, once. */
  complete: z.boolean().optional().catch(false),
  why_vi: z.string().catch(""),
  /** Score and threshold are points on one scale; null from reports stored before the flag. */
  scored: z.boolean().nullable().catch(null).default(null),
  target_skill: z.string().catch("").default(""),
});
export type MissionResult = z.infer<typeof missionResultSchema>;

export const reportSchema = z.object({
  // a challenge played in a lesson too short to grade has a challenge but no scores
  scores: z
    .object({
      overall: z.number(),
      speaking: z.number(),
      listening: z.number(),
      parts: z.record(z.string(), z.number()),
      partial: z.boolean(),
      /** The most the lesson could score for how little the learner said (when it bit). */
      cap: z.number().nullable().catch(null).default(null),
      /** Why the score is lower than its parts, in Vietnamese. */
      notes: z.array(z.string()).catch([]).default([]),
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
  mission: missionResultSchema.nullable().catch(null).default(null),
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
  evidence: z.array(evidenceSchema).catch([]).default([]),
  /** The skills today, for those this lesson did not measure. */
  competency: competencySchema.nullable().optional().catch(null),
  /** Sentences Emma had the learner say: how clearly at the first and at the last try. */
  pronunciation: z
    .array(
      z.object({
        text: z.string(),
        tries: z.number(),
        first: z.number(),
        last: z.number(),
        weak: z.array(z.string()).catch([]),
      }),
    )
    .optional()
    .catch([]),
});
export type Practised = NonNullable<z.infer<typeof lessonDetailSchema>["pronunciation"]>[number];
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
  words: z.array(
    z.object({
      en: z.string(),
      vi: z.string(),
      count: z.number(),
      /** dictionary IPA, without slashes; "" when it could not be read */
      ipa: z.string().optional().catch(undefined),
    }),
  ),
  /** How many there are in all (the lists hold the first `limit`). */
  mistakesTotal: z.number().optional(),
  wordsTotal: z.number().optional(),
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
  readonly commitDays?: number;
  /** The level the learner says they are at: no placement test (absent: they take it) ... */
  readonly startCefr?: string;
  /** ... and, admin only, fixed there at once (to try how Emma teaches at that level). */
  readonly fixedLevel?: boolean;
}
