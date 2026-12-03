/**
 * What the course card's buttons do: register (quote, then pay), the final exam, extend, give
 * up; and the statement of a course that just ended, shown once on the home page. Kept out of
 * coach.ts so that file stays small; the coach hands in what it owns (toast, redraw, missions).
 */
import { ApiError } from "./api/client";
import type { Course, CourseChoice, Courses, Quote, Wallet } from "./api/course-schemas";
import type { Mission } from "./api/schemas";
import { abandonQuestion, type CourseActions, confirmSheet } from "./ui/course";
import { extendSheet, longDate } from "./ui/course-extend";
import { openRegisterSheet } from "./ui/course-register";
import { statementCard, statementView } from "./ui/statement";

export interface CourseApi {
  quote?(profileId: string, choice: CourseChoice): Promise<Quote>;
  courses?(profileId: string): Promise<Courses>;
  startCourse?(profileId: string, choice: CourseChoice): Promise<Course>;
  extendCourse?(profileId: string, until: string): Promise<Course>;
  courseExam?(profileId: string): Promise<Mission>;
  abandonCourse?(profileId: string): Promise<Course>;
  wallet?(profileId: string, before?: number): Promise<Wallet>;
}

export interface CourseFlowDeps {
  readonly host: HTMLElement;
  readonly api: CourseApi;
  readonly toast: (text: string) => void;
  /** Draw the home page again (the course changed). */
  readonly refresh: () => void;
  /** Show a mission's rules, then start it ("Bắt đầu"). */
  readonly startMission: (mission: Mission) => void;
  /** True (and says so) when nothing may be changed: an admin looking at a learner. */
  readonly readOnly?: () => boolean;
}

const FAILED = "Không thực hiện được. Bạn thử lại nhé.";
const SEEN_KEY = "tutor.seenStatements";

function said(error: unknown): string {
  return error instanceof ApiError ? error.messageVi : FAILED;
}

async function attempt(d: CourseFlowDeps, run: () => Promise<unknown>, done?: string) {
  try {
    await run();
    if (done) d.toast(done);
  } catch (error) {
    d.toast(said(error));
  }
  d.refresh();
}

export function courseActions(
  profileId: string,
  course: Course | null,
  d: CourseFlowDeps,
): CourseActions {
  const api = d.api;
  const actions: CourseActions = {
    onRegister: () => {
      if (!api.quote || !api.startCourse) return;
      const quote = api.quote.bind(api);
      const start = api.startCourse.bind(api);
      openRegisterSheet(d.host, {
        quote: (choice) => quote(profileId, choice),
        onConfirm: (choice) =>
          void attempt(d, () => start(profileId, choice), "Đã nạp học phí. Khoá học bắt đầu!"),
      });
    },
    onExam: () => {
      if (!api.courseExam) return;
      const open = api.courseExam.bind(api);
      void (async () => {
        try {
          d.startMission(await open(profileId));
        } catch (error) {
          d.toast(said(error));
          d.refresh();
        }
      })();
    },
    onExtend: () => {
      if (!api.extendCourse || !course) return;
      const extend = api.extendCourse.bind(api);
      extendSheet(d.host, course, (choice) => {
        const done = `Đã gia hạn ${choice.days} ngày, tới ${longDate(choice.until)}.`;
        void attempt(d, () => extend(profileId, choice.until), done);
      });
    },
    onAbandon: () => {
      if (!api.abandonCourse || !course) return;
      const abandon = api.abandonCourse.bind(api);
      confirmSheet(
        d.host,
        abandonQuestion(course),
        () => void attempt(d, () => abandon(profileId)),
      );
    },
  };
  const blocked = d.readOnly;
  if (!blocked) return actions;
  // every course action changes money or a course: none of them in the support view
  const guard =
    (run: () => void): (() => void) =>
    () => {
      if (!blocked()) run();
    };
  return {
    onRegister: guard(actions.onRegister),
    onExam: guard(actions.onExam),
    onExtend: guard(actions.onExtend),
    onAbandon: guard(actions.onAbandon),
  };
}

/** Statements already shown on the home page (this browser only; a lost list shows one again). */
export function seenStatements(store: Storage | null): Set<string> {
  try {
    const raw = JSON.parse(store?.getItem(SEEN_KEY) ?? "[]");
    return new Set(Array.isArray(raw) ? raw.map(String) : []);
  } catch {
    return new Set();
  }
}

export function markSeen(store: Storage | null, id: string): void {
  try {
    const seen = [...seenStatements(store), id].slice(-50);
    store?.setItem(SEEN_KEY, JSON.stringify(seen));
  } catch {
    // no storage: it may be shown again next time
  }
}

/** The newest settled course whose statement has not been shown yet. */
export function unseenSettled(courses: Courses, seen: ReadonlySet<string>): Course | null {
  const newest = courses.history.find((c) => c.statement !== null);
  return newest && !seen.has(newest.id) ? newest : null;
}

/** Put the statement of a course that just ended at the top of the home page, once. */
export async function showSettledOnce(
  page: HTMLElement,
  profileId: string,
  api: CourseApi,
  store: Storage | null,
): Promise<void> {
  if (!api.courses) return;
  let courses: Courses;
  try {
    courses = await api.courses(profileId);
  } catch {
    return; // the home page is fine without it
  }
  const course = unseenSettled(courses, seenStatements(store));
  const vm = course ? statementView(course) : null;
  const home = page.querySelector("[data-testid=home]");
  if (!course || !vm || !home || home.querySelector("[data-testid=statement]")) return;
  const card = statementCard(vm, () => {
    markSeen(store, course.id);
    card.remove();
  });
  home.insertBefore(card, home.children[1] ?? null);
}
