/** Reads text aloud with the browser's own voice. Opt-in per browser; the choice is kept in localStorage. */
const SPEAK_KEY = "traderz.speak";
const HEARD_KEY = "traderz.heardParts";
const PARTS_KEY = "traderz.speakParts";

export const canSpeak = () => "speechSynthesis" in window;
export const speakOn = () => localStorage.getItem(SPEAK_KEY) === "1";
export const setSpeakOn = (on: boolean) => (on ? localStorage.setItem(SPEAK_KEY, "1") : localStorage.removeItem(SPEAK_KEY));

/** Parts of the summary in the order they are spoken: from the big picture to what to do now. */
export const PARTS = ["month", "week", "day"] as const;
export type Part = (typeof PARTS)[number];

function read<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}

export const chosenParts = () => read<Part[]>(PARTS_KEY, ["day"]);
export const setChosenParts = (parts: Part[]) => localStorage.setItem(PARTS_KEY, JSON.stringify(parts));

/** What was already played to the end: symbol -> part -> key. The day part is due again every day. */
type Heard = Record<string, Partial<Record<Part, string>>>;
const stamp = (part: Part, key: string) => (part === "day" ? `${new Date().toDateString()} ${key}` : key);

export const wasHeard = (symbol: string, part: Part, key: string) =>
  read<Heard>(HEARD_KEY, {})[symbol]?.[part] === stamp(part, key);

export function markHeard(symbol: string, part: Part, key: string) {
  const all = read<Heard>(HEARD_KEY, {});
  localStorage.setItem(HEARD_KEY, JSON.stringify({ ...all, [symbol]: { ...all[symbol], [part]: stamp(part, key) } }));
}

/** Browsers may load their voices only after the first request. */
function voices(): Promise<SpeechSynthesisVoice[]> {
  const now = speechSynthesis.getVoices();
  if (now.length) return Promise.resolve(now);
  return new Promise((resolve) => {
    const done = () => {
      window.clearTimeout(timer);
      speechSynthesis.removeEventListener("voiceschanged", done);
      resolve(speechSynthesis.getVoices());
    };
    const timer = window.setTimeout(done, 1000);
    speechSynthesis.addEventListener("voiceschanged", done);
  });
}

let run = 0;
let queue: SpeechSynthesisUtterance[] = []; // Chrome drops the end event of an utterance nobody references

export function stopSpeaking() {
  run++;
  queue = [];
  if (canSpeak()) speechSynthesis.cancel();
}

/** Speaks one sentence after the other, replacing whatever is being said. Resolves to "stopped" when something else
 * replaced it. */
export async function speak(sentences: string[]): Promise<"done" | "stopped" | "failed"> {
  stopSpeaking();
  const mine = run;
  const english = (await voices()).filter((v) => v.lang.toLowerCase().startsWith("en"));
  if (mine !== run) return "stopped";
  // A voice installed on the device also works without internet.
  const voice = english.find((v) => v.localService && v.default) ?? english.find((v) => v.localService) ?? english[0];
  return new Promise((resolve) => {
    queue = sentences.map((text, i) => {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = voice?.lang ?? "en-US";
      if (voice) u.voice = voice;
      u.onerror = () => {
        const stopped = mine !== run;
        if (!stopped) stopSpeaking();
        resolve(stopped ? "stopped" : "failed");
      };
      if (i === sentences.length - 1) u.onend = () => resolve(mine === run ? "done" : "stopped");
      return u;
    });
    queue.forEach((u) => speechSynthesis.speak(u));
  });
}
