import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import AuthGate from "./components/Auth";
import TrackRecord from "./components/TrackRecord";
import { LegalPage, NoticeForm } from "./components/Legal";
import "./styles.css";

const path = location.pathname.replace(/\/$/, "");
const legalPage = path.match(/^\/legal\/(imprint|terms|privacy|risk)$/)?.[1];

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {/* Public pages share the bundle but show nothing else of the app and need no sign-in. */}
    {path === "/track-record" ? (
      <TrackRecord />
    ) : legalPage ? (
      <LegalPage name={legalPage} />
    ) : path === "/cancel" || path === "/withdraw" ? (
      <NoticeForm kind={path === "/cancel" ? "cancel" : "withdraw"} />
    ) : (
      <AuthGate>
        {(account, signOut) => (
          <App
            account={
              account.email
                ? { email: account.email, role: account.role, limits: account.limits, onSignOut: signOut }
                : undefined
            }
          />
        )}
      </AuthGate>
    )}
  </StrictMode>,
);
