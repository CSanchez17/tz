import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Brief } from "../api";
import {
  canSpeak,
  chosenParts,
  markHeard,
  PARTS,
  setChosenParts,
  setSpeakOn,
  speak,
  speakOn,
  stopSpeaking,
  wasHeard,
  type Part,
} from "../speak";

const PART_LABEL: Record<Part, [string, string]> = {
  day: ["Day", "What to do now"],
  week: ["Week", "What happened in the last finished week, with its high and low"],
  month: ["Month", "The long-term trend at the end of the last finished month"],
};

/** Month, week, day: the chosen parts, without those already heard unless `full`. */
function compose(b: Brief, chosen: Part[], full: boolean) {
  const due = (part: Part) => chosen.includes(part) && b[part] !== null && (full || !wasHeard(b.symbol, part, b[part].key));
  const parts = PARTS.filter(due);
  const background = [b.month, b.week].flatMap((p, i) => (p && due(PARTS[i]) ? p.sentences : []));
  let day: string[] = [];
  if (due("day")) {
    day = b.day.sentences;
    if (chosen.includes("month") && b.month?.conflict) day = [...day, b.month.conflict];
  } else if (chosen.includes("day")) day = [b.day.short];
  if (background.length && day.length) day = [day[0].replace(`${b.name}: `, "Today: "), ...day.slice(1)];
  return { parts, sentences: background.length ? [`${b.name}.`, ...background, ...day] : day };
}

// The asset on screen before this one, kept while the dashboard is closed: only a switch to another asset speaks.
let lastOpened: string | null = null;

/** Reads the summary of the selected asset aloud. When an asset is opened, the day part plays in full once a day (or when
 * its verdict changed) and then in one line; the week and month parts play once per finished week or month. */
export default function SpokenSummary({ symbol }: { symbol: string }) {
  const [on, setOn] = useState(speakOn);
  const [chosen, setChosen] = useState(chosenParts);
  const [text, setText] = useState("");
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const request = useRef(0);

  const stop = useCallback(() => {
    request.current++;
    stopSpeaking();
    setPlaying(false);
  }, []);

  const play = useCallback(
    async (full: boolean) => {
      stop();
      const mine = request.current;
      setPlaying(true);
      setError(null);
      try {
        const b = await api.brief(symbol);
        if (mine !== request.current) return;
        const { parts, sentences } = compose(b, chosenParts(), full);
        setText(sentences.join(" "));
        const result = !sentences.length ? "done" : canSpeak() ? await speak(sentences) : "failed";
        if (mine !== request.current) return;
        if (result === "done") parts.forEach((p) => markHeard(symbol, p, b[p]!.key));
        if (result === "failed") setError("This browser could not play a voice. The text is shown instead.");
      } catch (e) {
        if (mine !== request.current) return;
        setError((e as Error).message);
      }
      setPlaying(false);
    },
    [symbol, stop],
  );

  useEffect(() => {
    const switched = lastOpened !== null && lastOpened !== symbol;
    lastOpened = symbol;
    setText("");
    setError(null);
    if (switched && speakOn()) play(false);
    return stop;
  }, [symbol, play, stop]);

  const toggle = (checked: boolean) => {
    setSpeakOn(checked);
    setOn(checked);
    if (checked && chosen.length) play(true);
    else stop();
  };

  const choose = (part: Part, checked: boolean) => {
    const next = PARTS.filter((p) => (p === part ? checked : chosen.includes(p)));
    setChosenParts(next);
    setChosen(next);
  };

  return (
    <div className="spoken" role="group" aria-label="Spoken summary">
      <label title="Reads a short summary aloud each time you open another asset">
        <input type="checkbox" checked={on} onChange={(e) => toggle(e.target.checked)} /> Read aloud
      </label>
      <span className="spoken-parts" role="group" aria-label="Parts of the summary">
        {[...PARTS].reverse().map((p) => (
          <label key={p} title={PART_LABEL[p][1]}>
            <input type="checkbox" checked={chosen.includes(p)} onChange={(e) => choose(p, e.target.checked)} />{" "}
            {PART_LABEL[p][0]}
          </label>
        ))}
      </span>
      <button disabled={!playing && chosen.length === 0} onClick={() => (playing ? stop() : play(true))}>{playing ? "■ Stop" : "▶ Play summary"}</button>
      {text && <p data-testid="spoken-text">{text}</p>}
      {error && <p className="muted small">{error}</p>}
    </div>
  );
}
