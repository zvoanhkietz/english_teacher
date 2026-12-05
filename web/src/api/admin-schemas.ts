/** Lesson ratings and the admin page (`/api/rating-scale`, `/api/lessons/{id}/rating`,
 *  `/api/admin/*`). Tolerant: a field the server leaves out falls back to a safe default. */
import { z } from "zod";

export const KINDS = ["issue", "problem", "improve", "enhance"] as const;
export type Kind = (typeof KINDS)[number];
export const STATUSES = ["new", "doing", "done", "ignored"] as const;
export type Status = (typeof STATUSES)[number];

const kind = z.enum(KINDS).catch("issue");
const status = z.enum(STATUSES).catch("new");
const text = z.string().catch("").default("");
const count = z.number().int().catch(0).default(0);

export const ratingScaleSchema = z.array(
  z.object({ stars: z.number().int().min(1).max(5), label: z.string() }),
);
export type RatingScale = z.infer<typeof ratingScaleSchema>;

export const ratingSchema = z.object({
  stars: z.number().int().min(1).max(5),
  label: text,
  comment: text,
});
export type Rating = z.infer<typeof ratingSchema>;

export const lowRatingSchema = z.object({
  lessonId: z.string(),
  profileName: text,
  stars: z.number().int().catch(1),
  comment: text,
  reasonVi: z.string().nullable().catch(null).default(null),
  at: text,
});

export const groupSchema = z.object({
  kind,
  area: text,
  count,
  learners: count,
  open: count,
  latestVi: text,
  /** The notes in the group (to change their statuses at once). */
  itemIds: z.array(z.number().int()).catch([]).default([]),
  /** How many notes in each status. */
  statuses: z.record(z.string(), z.number()).catch({}).default({}),
  /** Solved notes that came back after their fix. */
  recurred: count,
  /** Open notes a commit may have solved (waiting for the admin). */
  suggested: count,
});
export type Group = z.infer<typeof groupSchema>;

export const itemSchema = z.object({
  id: z.number().int(),
  lessonId: z.string().nullable().catch(null).default(null),
  profileName: text,
  kind,
  area: text,
  textVi: text,
  quote: text,
  /** "emma": a sign of danger she heard during the lesson (area "safety"), sent at once. */
  source: z.enum(["grader", "rating", "emma"]).catch("grader"),
  status,
  at: text,
  /** When it was marked done, and the commit that solved it ("" when marked by hand). */
  resolvedAt: z.string().nullable().catch(null).default(null),
  resolvedBy: text,
  resolvedNote: text,
  /** A commit Claude thinks may have solved it, waiting for the admin; and why. */
  suggestedBy: text,
  suggestedWhy: text,
  /** Solved, but a new note like it came in after the fix. */
  recurred: z.boolean().catch(false).default(false),
});
export type FeedbackItem = z.infer<typeof itemSchema>;

export const learnerCardSchema = z.object({
  profileId: z.string(),
  name: text,
  account: z.string().nullable().catch(null).default(null),
  lessons: count,
  minutes: count,
  averageStars: z.number().nullable().catch(null).default(null),
  issues: z.array(z.string()).catch([]).default([]),
  weakest: z.object({ skill: z.string(), band: z.string() }).nullable().catch(null).default(null),
  kind: z.string().catch("adult").default("adult"),
  cefr: z.string().nullable().catch(null).default(null),
  createdAt: z.string().nullable().catch(null).default(null),
  /** Every lesson, not only those of the period. */
  totalLessons: count,
  lastLessonAt: z.string().nullable().catch(null).default(null),
  /** In a lesson with Emma right now, since then (ISO); null: not now. */
  liveSince: z.string().nullable().catch(null).default(null),
});
export type LearnerCard = z.infer<typeof learnerCardSchema>;

/** Who is in a lesson with Emma right now: profile id -> since when (GET /api/admin/live). */
export const liveSchema = z.object({
  live: z.record(z.string(), z.string()).catch({}).default({}),
});

export const digestSchema = z.object({
  createdAt: text,
  summary_vi: text,
  actions: z
    .array(
      z.object({
        kind,
        priority: z.enum(["high", "medium", "low"]).catch("medium"),
        title_vi: text,
        why_vi: text,
        count: z.number().int().nullable().catch(null).optional(),
        /** Where the action stands (set on the admin page). */
        status: status.catch("new").default("new"),
      }),
    )
    .catch([])
    .default([]),
});
export type Digest = z.infer<typeof digestSchema>;

const usd = z.number().catch(0).default(0);

/** What Claude used: tokens, and its cost in USD (API prices) and in credit. */
export const usageSchema = z.object({
  inputTokens: count,
  outputTokens: count,
  cacheReadTokens: count,
  cacheWriteTokens: count,
  costUsd: usd,
  costCredit: usd,
});
export type UsageOut = z.infer<typeof usageSchema>;

export const learnerCostSchema = usageSchema.extend({
  profileId: z.string().nullable().catch(null).default(null),
  name: text,
  account: z.string().nullable().catch(null).default(null),
  lessons: count,
  /** The AI fee the learner paid (credit). */
  feeCredit: z.number().catch(0).default(0),
  /** The fee minus Claude's cost (credit): below zero, the learner costs more than they pay. */
  marginCredit: z.number().catch(0).default(0),
});
export type LearnerCost = z.infer<typeof learnerCostSchema>;

export const aiUsageSchema = z.object({
  days: z.number().int().catch(30),
  usdToCredit: z.number().catch(26),
  /** The first call whose tokens were counted (older lessons have their cost only). */
  countedSince: z.string().nullable().catch(null).default(null),
  learners: z.array(learnerCostSchema).catch([]).default([]),
  system: usageSchema,
  total: learnerCostSchema.omit({ profileId: true, name: true, account: true }),
});
export type AiUsage = z.infer<typeof aiUsageSchema>;

export const overviewSchema = z.object({
  days: z.number().int().catch(30),
  ratings: z.object({
    count,
    average: z.number().nullable().catch(null).default(null),
    stars: z.record(z.string(), z.number()).catch({}).default({}),
    low: z.array(lowRatingSchema).catch([]).default([]),
  }),
  groups: z.array(groupSchema).catch([]).default([]),
  items: z.array(itemSchema).catch([]).default([]),
  learners: z.array(learnerCardSchema).catch([]).default([]),
  digest: digestSchema.nullable().catch(null).default(null),
  aiUsage: aiUsageSchema.nullable().catch(null).default(null),
  /** Where a commit is shown on the web ("https://github.com/o/r"); null: nowhere. */
  commitBase: z.string().nullable().catch(null).default(null),
});
export type Overview = z.infer<typeof overviewSchema>;
