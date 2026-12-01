/**
 * The wallet and courses, as the server sends them (zod: the network is a system boundary).
 * 1 credit = 1 000 đ. Server: tutor/api/course_schemas.py, rules in learner/tuition.py.
 */
import { z } from "zod";

export const GOALS = ["A2", "B1", "B2", "C1"] as const;
export type Goal = (typeof GOALS)[number];
export const COURSE_MONTHS = [1, 2, 3, 4, 5, 6, 9, 12] as const;

export const statementSchema = z.object({
  /** passed | failed | abandoned */
  outcome: z.string(),
  lines: z.array(z.object({ labelVi: z.string(), amount: z.number() })).default([]),
  refund: z.number().default(0),
  reasonVi: z.string().default(""),
});
export type Statement = z.infer<typeof statementSchema>;

export const courseSchema = z.object({
  id: z.string(),
  goalCefr: z.string(),
  months: z.number(),
  daysPerWeek: z.number(),
  tuition: z.number(),
  startedOn: z.string(),
  endsOn: z.string(),
  /** active | passed | failed | abandoned */
  status: z.string(),
  /** the one extension, in days (0: none yet) */
  extraDays: z.number().default(0),
  attempts: z.number().default(0),
  maxAttempts: z.number().default(2),
  bestScore: z.number().nullable().default(null),
  daysLeft: z.number().default(0),
  aiFees: z.number().default(0),
  fundLeft: z.number().default(0),
  missionsPassed: z.number().default(0),
  missionsNeeded: z.number().default(1),
  examOpen: z.boolean().default(false),
  examOpensOn: z.string().nullable().default(null),
  canExtend: z.boolean().default(false),
  /** the latest last day an extension may choose (a month past the end) */
  extendUntilMax: z.string().nullable().default(null),
  extendFee: z.number().default(0),
  passMark: z.number().default(70),
  statement: statementSchema.nullable().catch(null).default(null),
  settledAt: z.string().nullable().default(null),
});
export type Course = z.infer<typeof courseSchema>;

export const coursesSchema = z.object({
  current: courseSchema.nullable().catch(null).default(null),
  history: z.array(courseSchema).catch([]).default([]),
});
export type Courses = z.infer<typeof coursesSchema>;

export const quoteSchema = z.object({
  goalCefr: z.string(),
  months: z.number(),
  daysPerWeek: z.number(),
  monthly: z.number(),
  tuition: z.number(),
  balance: z.number(),
  enough: z.boolean(),
  endsOn: z.string(),
});
export type Quote = z.infer<typeof quoteSchema>;

export const walletEventSchema = z.object({
  id: z.number(),
  /** grant | course_deposit | refund | ai_fee */
  kind: z.string(),
  amount: z.number(),
  balanceAfter: z.number(),
  courseId: z.string().nullable().default(null),
  detail: z.string().default(""),
  at: z.string(),
});
export type WalletEvent = z.infer<typeof walletEventSchema>;

export const walletSchema = z.object({
  balance: z.number(),
  creditVnd: z.number().default(1000),
  events: z.array(walletEventSchema).default([]),
  more: z.boolean().default(false),
});
export type Wallet = z.infer<typeof walletSchema>;

/** What the learner chooses when registering a course. */
export interface CourseChoice {
  readonly goalCefr: Goal;
  readonly months: number;
  readonly daysPerWeek: number;
}
