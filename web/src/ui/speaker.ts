/**
 * Read English aloud for self-study (the notebook): Emma's own English voice from the server,
 * or the browser's en-US voice if that fails. One sound at a time: a new one stops the last.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export type FetchVoice = (text: string) => Promise<Blob>;

interface Playing {
  readonly stop: () => void;
}

let playing: Playing | null = null;

function playBlob(blob: Blob): Promise<void> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    const done = (): void => {
      URL.revokeObjectURL(url);
      resolve();
    };
    audio.addEventListener("ended", done);
    audio.addEventListener("error", () => {
      URL.revokeObjectURL(url);
      reject(new Error("audio"));
    });
    playing = {
      stop: () => {
        audio.pause();
        done();
      },
    };
    audio.play().catch(reject);
  });
}

function speakInBrowser(text: string): Promise<void> {
  const synth = globalThis.speechSynthesis;
  if (!synth || typeof SpeechSynthesisUtterance === "undefined") return Promise.resolve();
  return new Promise((resolve) => {
    const say = new SpeechSynthesisUtterance(text);
    say.lang = "en-US";
    say.rate = 0.9;
    say.addEventListener("end", () => resolve());
    say.addEventListener("error", () => resolve());
    playing = {
      stop: () => {
        synth.cancel();
        resolve();
      },
    };
    synth.speak(say);
  });
}

/** Say `text`; resolves when it has finished (or was stopped by another one). */
export async function sayEnglish(text: string, voice: FetchVoice): Promise<void> {
  playing?.stop();
  playing = null;
  try {
    await playBlob(await voice(text));
  } catch {
    await speakInBrowser(text);
  }
}

/** A small speaker button that reads `text`, showing when it plays. */
export function speakerButton(text: string, voice: FetchVoice): HTMLButtonElement {
  const label = `Nghe: ${text}`;
  const button = el(
    "button",
    { class: "speak-btn", type: "button", "aria-label": label, title: "Nghe phát âm chuẩn" },
    [lineIcon("speaker", 16)],
  );
  button.addEventListener("click", () => {
    button.classList.add("playing");
    button.setAttribute("aria-pressed", "true");
    void sayEnglish(text, voice).finally(() => {
      button.classList.remove("playing");
      button.setAttribute("aria-pressed", "false");
    });
  });
  return button;
}
