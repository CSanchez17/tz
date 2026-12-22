/** Reads text aloud with the browser's own voice. Opt-in per browser; the choice is kept in localStorage. */
const SPEAK_KEY = "traderz.speak";
const HEARD_KEY = "traderz.heard";

export const canSpeak = () => "speechSynthesis" in window;
export const speakOn = () => localStorage.getItem(SPEAK_KEY) === "1";
export const setSpeakOn = (on: boolean) => (on ? localStorage.setItem(SPEAK_KEY, "1") : localStorage.removeItem(SPEAK_KEY));

const today = () => new Date().toDateString();

/** Today's fully played summaries: symbol -> brief key. */
function heard(): Record<string, string> {
  try {
    const saved = JSON.parse(localStorage.getItem(HEARD_KEY) ?? "{}");
    return saved.day === today() ? saved.keys : {};
  } catch {
    return {};
  }
}
export const wasHeard = (symbol: string, key: string) => heard()[symbol] === key;
export const markHeard = (symbol: string, key: string) =>
  localStorage.setItem(HEARD_KEY, JSON.stringify({ day: today(), keys: { ...heard(), [symbol]: key } }));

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
