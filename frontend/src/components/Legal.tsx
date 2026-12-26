import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { legal, type LegalPage as Page, type NoticeReceipt } from "../api";

/** Links every page of the edition with accounts must show: both consumer buttons and the legal texts. */
export function LegalLinks() {
  return (
    <nav className="legal-links" aria-label="Legal">
      <a href="/cancel" className="legal-button">
        Verträge hier kündigen
      </a>
      <a href="/withdraw" className="legal-button">
        Vertrag widerrufen
      </a>
      <a href="/legal/imprint">Imprint</a>
      <a href="/legal/terms">Terms</a>
      <a href="/legal/privacy">Privacy</a>
      <a href="/legal/risk">Risk notice</a>
    </nav>
  );
}

/** **bold**, `code` and [text](/path) inside a line, as React elements (no HTML from the text is ever rendered). */
function inline(text: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /\*\*(.+?)\*\*|`(.+?)`|\[(.+?)\]\((\/[^\s)]*|https:\/\/[^\s)]+)\)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index! > last) out.push(text.slice(last, m.index));
    if (m[1]) out.push(<strong key={m.index}>{m[1]}</strong>);
    else if (m[2]) out.push(<code key={m.index}>{m[2]}</code>);
    else out.push(<a key={m.index} href={m[4]}>{m[3]}</a>);
    last = m.index! + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

/** The small Markdown subset of the legal texts: headings, paragraphs, lists and tables. */
function Markdown({ text }: { text: string }) {
  const blocks = text.trim().split(/\n\s*\n/);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n");
        if (block.startsWith("# ")) return <h1 key={i}>{inline(block.slice(2))}</h1>;
        if (block.startsWith("## ")) return <h2 key={i}>{inline(block.slice(3))}</h2>;
        if (lines.every((l) => l.startsWith("- ") || l.startsWith("  "))) {
          const items = block.split(/\n(?=- )/).map((l) => l.slice(2).replace(/\n\s+/g, " "));
          return (
            <ul key={i}>
              {items.map((item, j) => (
                <li key={j}>{inline(item)}</li>
              ))}
            </ul>
          );
        }
        if (lines.every((l) => l.startsWith("|"))) {
          const cells = (l: string) => l.slice(1, -1).split("|").map((c) => c.trim());
          const [head, , ...rows] = lines;
          return (
            <div className="table-wrap" key={i}>
              <table className="table legal-table">
                <thead>
                  <tr>
                    {cells(head).map((c, j) => (
                      <th key={j}>{inline(c)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, j) => (
                    <tr key={j}>
                      {cells(r).map((c, k) => (
                        <td key={k}>{inline(c)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        return (
          <p key={i}>
            {lines.map((l, j) => (
              <span key={j}>
                {j > 0 && <br />}
                {inline(l)}
              </span>
            ))}
          </p>
        );
      })}
    </>
  );
}

function Shell({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `Traderz · ${title}`;
  }, [title]);
  return (
    <div className="app legal-page">
      <header>
        <a className="brand" href="/">
          Trader<span>z</span>
        </a>
        <strong>{title}</strong>
      </header>
      <main className="track">{children}</main>
      <footer>
        <LegalLinks />
      </footer>
    </div>
  );
}

/** Imprint, terms, privacy policy or risk notice. All are drafts until a lawyer checks them. */
export function LegalPage({ name }: { name: string }) {
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    legal.page(name).then(setPage).catch((e: Error) => setError(e.message));
  }, [name]);
  return (
    <Shell title={page?.title ?? "Legal"}>
      <section className="card legal-text">
        {page && (
          <p className="draft-banner" role="note">
            {page.draft}
          </p>
        )}
        {error && <p className="error">{error}</p>}
        {page ? <Markdown text={page.markdown} /> : !error && <p className="muted">Loading…</p>}
      </section>
    </Shell>
  );
}

function Receipt({ receipt }: { receipt: NoticeReceipt }) {
  const href = URL.createObjectURL(new Blob([receipt.text], { type: "text/plain" }));
  return (
    <section className="card" role="status" aria-label="Confirmation">
      <h2>{receipt.title}</h2>
      <pre className="receipt">{receipt.text}</pre>
      <p className="muted small">We also sent this confirmation to your email address. Keep it for your records.</p>
      <a className="legal-button" href={href} download={`traderz-${receipt.kind}-${receipt.id}.txt`}>
        Save confirmation
      </a>
    </section>
  );
}

/** "Verträge hier kündigen" (§ 312k BGB) or "Vertrag widerrufen" (§ 356a BGB). Works without signing in. */
export function NoticeForm({ kind }: { kind: "cancel" | "withdraw" }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [contract, setContract] = useState("Traderz subscription");
  const [type, setType] = useState("ordinary");
  const [reason, setReason] = useState("");
  const [effective, setEffective] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<NoticeReceipt | null>(null);
  const cancel = kind === "cancel";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setReceipt(
        cancel
          ? await legal.cancel({
              name, email, contract, cancel_type: type,
              reason: type === "extraordinary" ? reason : undefined,
              effective: effective || undefined,
            })
          : await legal.withdraw({ name, email, contract }),
      );
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell title={cancel ? "Cancel contract" : "Withdraw from contract"}>
      {receipt ? (
        <Receipt receipt={receipt} />
      ) : (
        <form className="card notice-form" onSubmit={submit}>
          <h1>{cancel ? "Verträge hier kündigen" : "Vertrag widerrufen"}</h1>
          <p className="muted">
            {cancel
              ? "Cancel your Traderz subscription. No sign-in needed. You get a confirmation at once and by email."
              : "Withdraw from your Traderz contract within 14 days of ordering, without giving a reason. You get a confirmation at once and by email."}
          </p>
          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}
          <label>
            Your name
            <input required value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" />
          </label>
          <label>
            Email address of your account (the confirmation goes here)
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
          </label>
          <label>
            Contract
            <input required value={contract} onChange={(e) => setContract(e.target.value)} />
          </label>
          {cancel && (
            <>
              <label>
                Type of cancellation
                <select value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="ordinary">Ordinary cancellation</option>
                  <option value="extraordinary">Extraordinary cancellation (for good cause)</option>
                </select>
              </label>
              {type === "extraordinary" && (
                <label>
                  Reason
                  <textarea required value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
                </label>
              )}
              <label>
                End the contract on (leave empty for the earliest possible date)
                <input type="date" value={effective} onChange={(e) => setEffective(e.target.value)} />
              </label>
            </>
          )}
          <button className="primary" type="submit" disabled={busy}>
            {cancel ? "jetzt kündigen" : "Widerruf bestätigen"}
          </button>
        </form>
      )}
    </Shell>
  );
}
