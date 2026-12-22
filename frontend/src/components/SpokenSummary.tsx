import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { canSpeak, markHeard, setSpeakOn, speak, speakOn, stopSpeaking, wasHeard } from "../speak";

// The asset on screen before this one, kept while the dashboard is closed: only a switch to another asset speaks.
let lastOpened: string | null = null;

/** Reads the summary of the selected asset aloud: in full once a day (or when its verdict changed), then in one line. */
export default function SpokenSummary({ symbol }: { symbol: string }) {
  const [on, setOn] = useState(speakOn);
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
        const short = !full && wasHeard(symbol, b.key);
        const sentences = short ? [b.short] : b.sentences;
        setText(sentences.join(" "));
        const result = canSpeak() ? await speak(sentences) : "failed";
        if (mine !== request.current) return;
        if (result === "done" && !short) markHeard(symbol, b.key);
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
    if (checked) play(true);
    else stop();
  };

  return (
    <div className="spoken" role="group" aria-label="Spoken summary">
      <label title="Reads a short summary aloud each time you open another asset">
        <input type="checkbox" checked={on} onChange={(e) => toggle(e.target.checked)} /> Read aloud
      </label>
      <button onClick={() => (playing ? stop() : play(true))}>{playing ? "■ Stop" : "▶ Play summary"}</button>
      {text && <p data-testid="spoken-text">{text}</p>}
      {error && <p className="muted small">{error}</p>}
    </div>
  );
}
