/**
 * What a sentence calls for, read from its words (pure): she nods at "Well done!", tilts her head
 * at a question, shakes it at "Not quite." This keeps her body in step with her speech even when
 * the teacher model writes no <mood/> or <gesture/> tag; a tag always wins over a cue.
 *
 * A wrong cue is worse than none (a goodbye wave in the middle of an explanation), so the rules
 * are narrow: mostly the first words of the sentence, and never words she is only quoting.
 */

export interface SpeechCue {
  readonly gesture: string | null;
  readonly mood: string | null;
}

export interface Acting extends SpeechCue {
  /** How long the gesture is held, so it lasts about as long as the words it goes with. */
  readonly hold: number;
  /** The mood was written by the teacher (a tag): it stays for the rest of her turn. */
  readonly moodFromTag: boolean;
}

interface Rule {
  readonly test: RegExp;
  readonly gesture: string | null;
  readonly mood: string | null;
}

const NO_CUE: SpeechCue = { gesture: null, mood: null };

/** First match wins: the more specific meanings come first. */
const EN_RULES: readonly Rule[] = [
  {
    test: /^(hi|hello|hey|welcome|good (morning|afternoon|evening))\b/i,
    gesture: "wave",
    mood: "happy",
  },
  {
    test: /^(bye|goodbye|see you|good night|take care[!,.])|[!,.] (bye|goodbye|see you( \w+){0,2})[!.]*$/i,
    gesture: "wave",
    mood: "happy",
  },
  {
    test: /^(oh no|sorry to hear|that's (so |really |very )?sad|too bad|what a pity)\b|\bi'm (so |really |very )?sorry\b/i,
    gesture: null,
    mood: "sad",
  },
  {
    test: /^(not quite|not exactly|so close|oops)\b|^(almost|close|nearly|careful|no)[!,.]/i,
    gesture: "shake",
    mood: "neutral",
  },
  {
    test: /^(perfect|excellent|well done|great job|good job|amazing|brilliant|fantastic|awesome|bingo)\b/i,
    gesture: "thumbup",
    mood: "happy",
  },
  {
    test: /^(great|good|nice|wonderful|exactly|yes|that's right|that's it|you got it|i love)\b|^(correct|right)[!,.]/i,
    gesture: "nod",
    mood: "happy",
  },
  { test: /^(wow\b|really\?|oh!|no way\b|what\?!)/i, gesture: null, mood: "surprised" },
  {
    test: /^(hmm\b|well,|let me think\b|let me see\b|let's see\b|um\b)/i,
    gesture: "think",
    mood: "thinking",
  },
  {
    test: /\b(i'm not sure|i don't know|who knows|it depends)\b/i,
    gesture: "shrug",
    mood: "neutral",
  },
  {
    test: /^(remember\b|a tip\b|here's a tip\b|tip:|listen carefully\b|be careful\b|note that\b)|\b(the rule is|we say|we don't say|instead of)\b/i,
    gesture: "index",
    mood: "neutral",
  },
  {
    test: /\b(for example|for instance|such as|you can say|you could say|how about)\b|^let's\b/i,
    gesture: "open",
    mood: null,
  },
  {
    test: /\b(your turn|try again|repeat after me|say it|can you say|go ahead|tell me|what about you|and you)\b/i,
    gesture: "lean",
    mood: "curious",
  },
];

/** JavaScript's \b does not know Vietnamese letters, so these end on a space, a mark or the end. */
const VI_END = "(?=[\\s!,.:;?]|$)";
const vi = (starts: string): RegExp => new RegExp(`^(${starts})${VI_END}`, "i");

const VI_RULES: readonly Rule[] = [
  {
    test: vi("đúng rồi|chính xác|giỏi lắm|tốt lắm|tuyệt vời|tuyệt lắm|hay lắm|rất tốt"),
    gesture: "nod",
    mood: "happy",
  },
  // "Tuyệt!" is praise; "Tuyệt đối không…" (never…) is not
  { test: /^tuyệt(?=[!,.]|$)/i, gesture: "nod", mood: "happy" },
  { test: vi("chưa đúng|gần đúng|suýt đúng|chưa chính xác"), gesture: "shake", mood: "neutral" },
  { test: vi("xin chào|chào"), gesture: "wave", mood: "happy" },
  { test: vi("lưu ý|nhớ là|nhớ nhé|mẹo nhỏ|mẹo|chú ý"), gesture: "index", mood: "neutral" },
];

/** A sentence that starts like this is not cheerful, even with "!" at the end. */
const STERN = /^(no|not|don't|do not|never|stop|wait|careful)\b/i;

const QUOTED = /"[^"]*"|“[^”]*”|(^|[\s(])'.+?'(?=[\s!),.:;?]|$)/g;
const CLOSERS = /["'”’)\]]+$/;

/** The sentence without the words she only quotes ("We say 'sorry' when…"). */
function ownWords(text: string): string {
  return text.normalize("NFC").replace(QUOTED, "$1").replace(/\s+/g, " ").trim();
}

/** The cue of one spoken sentence (or short run of sentences). */
export function speechCue(text: string, lang: string): SpeechCue {
  const said = ownWords(text);
  if (!said) return NO_CUE;
  const rule = (lang === "vi" ? VI_RULES : EN_RULES).find((r) => r.test.test(said));
  const ending = text.trim().replace(CLOSERS, "");
  const asks = ending.endsWith("?");
  if (rule) {
    // a plain sentence that ends by asking ("Remember the rule?") looks curious
    return { gesture: rule.gesture, mood: asks && rule.mood === "neutral" ? "curious" : rule.mood };
  }
  if (asks) return { gesture: null, mood: "curious" };
  if (ending.endsWith("!") && !STERN.test(said)) return { gesture: null, mood: "happy" };
  return NO_CUE;
}

const SECONDS_PER_WORD = 0.33;
const HOLD_SHARE = 0.6; // the gesture covers the main part of the sentence, not all of it
export const MIN_HOLD_S = 0.7;
export const MAX_HOLD_S = 2.2;

export function gestureHold(text: string): number {
  const words = text.trim().split(/\s+/).filter(Boolean).length;
  return Math.min(MAX_HOLD_S, Math.max(MIN_HOLD_S, words * SECONDS_PER_WORD * HOLD_SHARE));
}

/** What she does as a segment starts to be heard: her own tags first, then what the words say. */
export function segmentActing(
  tags: { readonly gesture?: string | null; readonly mood?: string | null },
  text: string,
  lang: string,
): Acting {
  const cue = speechCue(text, lang);
  return {
    gesture: tags.gesture ?? cue.gesture,
    mood: tags.mood ?? cue.mood,
    hold: gestureHold(text),
    moodFromTag: Boolean(tags.mood),
  };
}

export interface MoodNow {
  /** The feeling to show for this segment. */
  readonly show: string;
  /** The feeling the teacher wrote for this turn, if any: plain sentences return to it. */
  readonly turnMood: string | null;
}

/**
 * The feeling for one segment. A tag sets the mood of the turn; a cue read from the words lasts
 * for its own sentence only, so "I'm sorry" does not leave her sad through the explanation that
 * follows; a plain sentence returns to the turn's mood, or to a neutral face.
 */
export function moodNow(acting: Acting, turnMood: string | null): MoodNow {
  if (acting.mood && acting.moodFromTag) return { show: acting.mood, turnMood: acting.mood };
  return { show: acting.mood ?? turnMood ?? "neutral", turnMood };
}
