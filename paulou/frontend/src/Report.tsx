import { useId, useState, type ReactNode } from "react";
import { ApiError, sendReport } from "./api";
import { FlagIcon } from "./icons";
import type { LessonIssue, Report } from "./types";

// "I don't agree" (Decision Log D80, D81). Reporting is voluntary, so it asks
// for as little as possible: nothing for a result, and for a lesson an optional
// tap in the learner's own terms (what they see, say and hear), not the names
// of our pipeline stages. The text in each panel says what leaves the browser;
// keep it true when `Report` or the backend's RETENTION_DAYS changes.

const ISSUES: { id: LessonIssue; label: string }[] = [
  { id: "split", label: "Where it is split" },
  { id: "pronunciation", label: "Pronunciation" },
  { id: "audio", label: "Audio" },
];

function ReportPanel({
  openLabel,
  sendLabel,
  sent,
  what,
  children,
  onSend,
}: {
  openLabel: string;
  sendLabel: string;
  sent: boolean;
  what: string;
  children?: ReactNode;
  onSend: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const panel = useId();

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      await onSend();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <p className="note" role="status">
        Thank you, your report was sent.
      </p>
    );
  }
  return (
    <div className="report">
      <button
        type="button"
        className="btn btn-soft btn-small"
        aria-expanded={open}
        aria-controls={open ? panel : undefined}
        onClick={() => setOpen(!open)}
      >
        <FlagIcon />
        <span>{openLabel}</span>
      </button>
      {open && (
        <div className="report-panel" id={panel}>
          {children}
          <p className="note">{what} Used only to fix mistakes, deleted after 6 months at most.</p>
          <div className="row">
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void send()}>
              {busy ? "Sending…" : sendLabel}
            </button>
            <button type="button" className="btn btn-soft" disabled={busy} onClick={() => setOpen(false)}>
              Cancel
            </button>
          </div>
          {error && (
            <p className="note warn" role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

/** In a word's result card. */
export function ReportResult({
  report,
  recording,
  sent,
  onSent,
}: {
  report: Report;
  recording: Blob;
  sent: boolean;
  onSent: () => void;
}) {
  return (
    <ReportPanel
      openLabel="I don't agree"
      sendLabel="Send with my recording"
      sent={sent}
      what="Sends your recording, the sentence and this result to the maker of Paulou."
      onSend={async () => {
        await sendReport(report, recording);
        onSent();
      }}
    />
  );
}

/** Under the sentence: chunks, links, transcription, model voice. */
export function ReportLesson({ context }: { context: Pick<Report, "typed_text" | "sentence" | "tab" | "unit_id"> }) {
  const [issues, setIssues] = useState<LessonIssue[]>([]);
  const [sent, setSent] = useState(false);
  const label = useId();
  const toggle = (id: LessonIssue) =>
    setIssues((now) => (now.includes(id) ? now.filter((i) => i !== id) : [...now, id]));
  return (
    <ReportPanel
      openLabel="Report a mistake"
      sendLabel="Send"
      sent={sent}
      what="Sends the sentence and its lesson to the maker of Paulou, without any recording."
      onSend={async () => {
        await sendReport({ ...context, kind: "lesson", issues });
        setSent(true);
      }}
    >
      <div className="report-issues" role="group" aria-labelledby={label}>
        <p id={label}>
          What looks or sounds wrong? <span className="note">You can skip this.</span>
        </p>
        <div className="row">
          {ISSUES.map(({ id, label: text }) => (
            <button
              key={id}
              type="button"
              className="report-chip"
              aria-pressed={issues.includes(id)}
              onClick={() => toggle(id)}
            >
              {text}
            </button>
          ))}
        </div>
      </div>
    </ReportPanel>
  );
}
