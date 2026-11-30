import { describe, expect, it } from "vitest";
import {
  type Acting,
  gestureHold,
  MAX_HOLD_S,
  MIN_HOLD_S,
  moodNow,
  segmentActing,
  speechCue,
} from "../../src/avatar/speech-cues";

describe("what a sentence calls for", () => {
  it.each([
    ["Hi Kiet! How are you today?", "wave", "happy"],
    ["Good morning!", "wave", "happy"],
    ["See you tomorrow, bye!", "wave", "happy"],
    ["Well done!", "thumbup", "happy"],
    ["Perfect! That is the past tense.", "thumbup", "happy"],
    ["Great, you remembered it.", "nod", "happy"],
    ["Yes, that's right.", "nod", "happy"],
    ["Not quite. Try the past tense.", "shake", "neutral"],
    ["Almost!", "shake", "neutral"],
    ["Hmm, let me think about that.", "think", "thinking"],
    ["Remember, we say went, not goed.", "index", "neutral"],
    ["For example, I went to the market.", "open", null],
    ["Now it's your turn.", "lean", "curious"],
    ["I'm not sure about that one.", "shrug", "neutral"],
  ])("%s -> %s, %s", (text, gesture, mood) => {
    expect(speechCue(text, "en")).toEqual({ gesture, mood });
  });

  it("a question looks curious, an exclamation happy, plain talk asks for nothing", () => {
    expect(speechCue("What did you eat for lunch?", "en")).toEqual({
      gesture: null,
      mood: "curious",
    });
    expect(speechCue("That sounds like a lot of fun!", "en")).toEqual({
      gesture: null,
      mood: "happy",
    });
    expect(speechCue("I went to the market yesterday.", "en")).toEqual({
      gesture: null,
      mood: null,
    });
    expect(speechCue("   ", "en")).toEqual({ gesture: null, mood: null });
  });

  it("feels for the learner and is surprised with them", () => {
    expect(speechCue("Oh no, I'm sorry to hear that.", "en").mood).toBe("sad");
    expect(speechCue("Wow, three languages!", "en").mood).toBe("surprised");
  });

  it("a tip that ends by asking looks curious, not flat", () => {
    expect(speechCue("Remember the rule?", "en")).toEqual({ gesture: "index", mood: "curious" });
  });

  it("does not mistake ordinary words for praise or a correction", () => {
    for (const plain of [
      "Close the door, please.",
      "Right now it is raining.",
      "And your sister lives there.",
      "Yesterday I went to the market.",
      "Correct the sentence below.",
      "Nicely put.",
      "Almost always we use the past tense here.",
      "Nearly everyone makes this mistake.",
      "Take care when you use this verb.",
      "Not too bad.",
    ]) {
      expect(speechCue(plain, "en"), plain).toEqual({ gesture: null, mood: null });
    }
    expect(speechCue("Do you remember your first day?", "en")).toEqual({
      gesture: null,
      mood: "curious",
    });
  });

  it("ignores words she is only quoting", () => {
    expect(speechCue("We say 'I'm sorry' when we make a mistake.", "en")).toEqual({
      gesture: "index",
      mood: "neutral",
    });
    expect(speechCue('You can say "Good night" before bed.', "en")).toEqual({
      gesture: "open",
      mood: null,
    });
    expect(speechCue("The word “bye” is short for goodbye.", "en").gesture).toBeNull();
    // her own apostrophes are not quotes
    expect(speechCue("Oh Kiet, I'm so sorry. That's hard.", "en").mood).toBe("sad");
  });

  it("a stern sentence is not cheerful just because it ends with !", () => {
    expect(speechCue("Don't say that!", "en").mood).toBeNull();
    expect(speechCue("Not that one!", "en").mood).toBeNull();
    expect(speechCue("No, try the past tense.", "en")).toEqual({
      gesture: "shake",
      mood: "neutral",
    });
  });

  it("sees a question or an exclamation that ends inside quotes or brackets", () => {
    expect(speechCue('Can you say "I went home"?', "en").mood).toBe("curious");
    expect(speechCue("What does it mean (in English)?", "en").mood).toBe("curious");
    expect(speechCue("She said it was fun!)", "en").mood).toBe("happy");
  });

  it("reads Vietnamese explanations too", () => {
    expect(speechCue("Đúng rồi, em nói rất tốt.", "vi")).toEqual({ gesture: "nod", mood: "happy" });
    expect(speechCue("Chưa đúng, thử lại nhé.", "vi").gesture).toBe("shake");
    expect(speechCue("Lưu ý: động từ ở thì quá khứ.", "vi").gesture).toBe("index");
    expect(speechCue("Em hiểu chưa?", "vi")).toEqual({ gesture: null, mood: "curious" });
    // English rules are not applied to Vietnamese
    expect(speechCue("Hi là xin chào.", "vi").gesture).toBeNull();
    expect(speechCue("Tuyệt! Em nhớ rồi đó.", "vi").gesture).toBe("nod");
    expect(speechCue("Tuyệt vời, em làm đúng rồi.", "vi").gesture).toBe("nod");
    // "tuyệt đối" (never) is not praise; a tip word in the middle is not a tip
    expect(speechCue("Tuyệt đối không dùng thì hiện tại ở đây.", "vi").gesture).toBeNull();
    expect(speechCue("Đây là một mẹo nhỏ.", "vi").gesture).toBeNull();
    // the same text typed with combining marks (NFD) reads the same
    expect(speechCue("Đúng rồi, tốt lắm.".normalize("NFD"), "vi").gesture).toBe("nod");
  });
});

describe("how long a gesture is held", () => {
  it("lasts about as long as the words, within limits", () => {
    expect(gestureHold("Yes!")).toBe(MIN_HOLD_S);
    const medium = gestureHold("Remember, we say went, not goed.");
    expect(medium).toBeGreaterThan(MIN_HOLD_S);
    expect(medium).toBeLessThan(MAX_HOLD_S);
    expect(gestureHold("word ".repeat(40))).toBe(MAX_HOLD_S);
  });
});

describe("acting for one spoken segment", () => {
  it("her own tags win over what the words suggest", () => {
    const acting = segmentActing({ gesture: "shrug", mood: "love" }, "Well done!", "en");
    expect(acting.gesture).toBe("shrug");
    expect(acting.mood).toBe("love");
    expect(acting.hold).toBe(MIN_HOLD_S);
  });

  it("without tags the words decide; a missing half is filled in", () => {
    expect(segmentActing({}, "Well done!", "en")).toMatchObject({
      gesture: "thumbup",
      mood: "happy",
    });
    expect(segmentActing({ gesture: null, mood: "sad" }, "Not quite.", "en")).toMatchObject({
      gesture: "shake",
      mood: "sad",
    });
    expect(segmentActing({}, "I live in Da Nang.", "en")).toMatchObject({
      gesture: null,
      mood: null,
    });
  });
});

describe("how long a feeling lasts", () => {
  const acting = (mood: string | null, moodFromTag: boolean): Acting => ({
    gesture: null,
    mood,
    hold: 1,
    moodFromTag,
  });

  it("a feeling the teacher wrote stays for the rest of her turn", () => {
    const first = moodNow(acting("love", true), null);
    expect(first).toEqual({ show: "love", turnMood: "love" });
    // the next sentence is plain: she keeps the feeling
    expect(moodNow(acting(null, false), first.turnMood)).toEqual({
      show: "love",
      turnMood: "love",
    });
  });

  it("a feeling read from the words lasts for its own sentence", () => {
    const sorry = moodNow(acting("sad", false), null);
    expect(sorry).toEqual({ show: "sad", turnMood: null });
    // the explanation after "I'm sorry" is not said with a sad face
    expect(moodNow(acting(null, false), sorry.turnMood).show).toBe("neutral");
  });

  it("a cue colours one sentence, then the turn's feeling returns", () => {
    const asked = moodNow(acting("curious", false), "happy");
    expect(asked).toEqual({ show: "curious", turnMood: "happy" });
    expect(moodNow(acting(null, false), asked.turnMood).show).toBe("happy");
  });

  it("segmentActing says where the mood came from", () => {
    expect(segmentActing({ mood: "sad" }, "Well done!", "en").moodFromTag).toBe(true);
    expect(segmentActing({}, "Well done!", "en").moodFromTag).toBe(false);
    expect(segmentActing({ mood: null }, "I see.", "en").moodFromTag).toBe(false);
  });
});
