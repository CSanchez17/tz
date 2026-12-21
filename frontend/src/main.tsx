import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import TrackRecord from "./components/TrackRecord";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {/* The public track-record page shares the bundle but shows nothing else of the app. */}
    {location.pathname.replace(/\/$/, "") === "/track-record" ? <TrackRecord /> : <App />}
  </StrictMode>,
);
