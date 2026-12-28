import { unitText } from "./unitText";
import { useEffect, useRef, useState } from "react";
import { ApiError, audioUrl, createAttempt } from "./api";
import { PlayButton } from "./PlayButton";
import { RecordButton } from "./Recorder";
import { LearnerResults } from "./LearnerResults";
import { ReportLesson } from "./Report";
import { panelId, tabId, Tabs } from "./Tabs";
import type { Attempt, Health, Sentence, Target } from "./types";
import { useRecorder } from "./useRecorder";
import { Words } from "./Words";

interface Props {
  sentence: Sentence;
  typedText: string;
  health: Health | null;
  onExpired: () => void;
}

const UNIT_KIND: Record<string, string> = {
  liaison_group: "liaison",
  elision_group: "elision",
};

export function Practice({ sentence, typedText, health, onExpired }: Props) {
  // "sentence" or a chunk index as a string. Chunks come first: the learner
  // drills the parts, then puts the whole sentence together (D59).
  const [tab, setTab] = useState<string>("0");
  const [unitId, setUnitId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [recordingUrl, setRecordingUrl] = useState<string | null>(null);
  const [recording, setRecording] = useState<Blob | null>(null);
  const [attemptNo, setAttemptNo] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const recorder = useRecorder();
  const lastUrl = useRef<string | null>(null);

  const wholeSentence = tab === "sentence";
  const chunkIndex = wholeSentence ? 0 : Number(tab);
  const chunk = sentence.chunks[chunkIndex];
  const target: Target = wholeSentence
    ? { kind: "sentence" }
    : unitId
      ? { kind: "unit", unitId }
      : { kind: "chunk", chunkIndex };

  useEffect(
    () => () => {
      if (lastUrl.current) URL.revokeObjectURL(lastUrl.current);
    },
    [],
  );

  const reset = () => {
    setAttempt(null);
    setError(null);
  };
  const chooseTab = (id: string) => {
    setTab(id);
    setUnitId(null);
    reset();
  };
  const chooseUnit = (id: string | null) => {
    setUnitId(id);
    reset();
  };

  const stopAndScore = async () => {
    const blob = await recorder.stop();
    if (!blob || blob.size === 0) return;
    if (lastUrl.current) URL.revokeObjectURL(lastUrl.current);
    lastUrl.current = URL.createObjectURL(blob);
    setRecordingUrl(lastUrl.current);
    setRecording(blob);
    setBusy(true);
    setError(null);
    try {
      setAttempt(await createAttempt(sentence.sentence_id, target, blob));
      setAttemptNo((n) => n + 1);
    } catch (e) {
      setAttempt(null);
      setError(e instanceof ApiError ? e : new ApiError(0, "unknown", "Something went wrong. Try again."));
    } finally {
      setBusy(false);
    }
  };

  const reports = health?.reports_enabled ?? false;
  const modelReady = health?.status === "ready";
  const unit = !wholeSentence && unitId ? chunk.units.find((u) => u.id === unitId) : null;
  // D85: without clips for the parts, every tab plays the whole sentence.
  const wholeOnly = !wholeSentence && !sentence.parts_audio;
  const clipTarget = wholeSentence || wholeOnly ? undefined : target;

  return (
    <div className="practice">
      <section className="sentence-card">
        <p className="sentence-text" lang="fr">
          {sentence.text}
        </p>
        {reports && <ReportLesson context={{ typed_text: typedText, sentence, tab, unit_id: unitId }} />}
      </section>

      <div className="tabbed">
      <Tabs
        idPrefix="practice"
        ariaLabel="What to practice"
        selected={tab}
        onSelect={chooseTab}
        items={[
          ...sentence.chunks.map((c) => ({
            id: String(c.index),
            label: (
              <span lang="fr">
                <span className="tab-num" aria-hidden="true">
                  {c.index + 1}
                </span>
                {c.text}
              </span>
            ),
          })),
          { id: "sentence", label: "Whole sentence" },
        ]}
      />

      <section
        className="panel tab-panel"
        role="tabpanel"
        id={panelId("practice", tab)}
        aria-labelledby={tabId("practice", tab)}
      >
        <div className="row">
          <PlayButton src={audioUrl(sentence.sentence_id, "normal", clipTarget)} label={wholeOnly ? "Listen to the whole sentence" : "Listen"} emoji="🔊" />
          <PlayButton src={audioUrl(sentence.sentence_id, "slow", clipTarget)} label="Listen slowly" emoji="🐢" />
        </div>
        {wholeOnly && (
          <p className="note">
            For this sentence, you can only listen to the whole sentence, not to each part. You can still record each part.
          </p>
        )}
        <p className="note listen-note">
          For a long sentence, "Listen slowly" can take a few seconds to start the first time.
        </p>

        {wholeSentence ? (
          <p className="note">
            Say the whole sentence in one go, as you would in a conversation. Results are grouped by chunk.
          </p>
        ) : (
        <div className="units" role="group" aria-label="Practice a single word or link">
          <button type="button" className={`unit ${unitId === null ? "is-active" : ""}`} onClick={() => chooseUnit(null)}>
            <span className="unit-words">Whole chunk</span>
          </button>
          {chunk.units.map((u) => (
            <button
              key={u.id}
              type="button"
              className={`unit ${u.id === unitId ? "is-active" : ""}`}
              onClick={() => chooseUnit(u.id)}
              aria-pressed={u.id === unitId}
            >
              <span className="unit-words" lang="fr">
                <Words unit={u} />
              </span>
              <span className="unit-ipa">/{u.ipa}/</span>
              {UNIT_KIND[u.type] && (
                <span className="unit-kind">
                  {UNIT_KIND[u.type]}
                  {u.liaison_consonant ? ` /${u.liaison_consonant}/` : ""}
                </span>
              )}
            </button>
          ))}
        </div>
        )}

        {!modelReady && health?.status !== "error" && (
          <p className="note">The speech model is still loading. Recording unlocks in a few seconds.</p>
        )}
        {health?.status === "error" && (
          <p className="note warn" role="alert">
            The speech model could not start. Check the server log.
          </p>
        )}

        <RecordButton
          state={recorder.state}
          disabled={!modelReady}
          busy={busy}
          onStart={() => void recorder.start()}
          onStop={() => void stopAndScore()}
          idleLabel={wholeSentence ? "Record the whole sentence" : unit ? `Record "${unitText(unit)}"` : "Record this chunk"}
        />

        {error && (
          <div className="note warn" role="alert">
            <p>{error.message}</p>
            {error.code === "sentence_not_found" && (
              <button type="button" className="btn btn-soft" onClick={onExpired}>
                Prepare again
              </button>
            )}
          </div>
        )}
      </section>
      </div>

      {attempt && (
        <LearnerResults
          key={attemptNo}
          attempt={attempt}
          sentence={sentence}
          recording={recording}
          recordingUrl={recordingUrl}
          // Not while a new recording is being scored: `recording` is then
          // already the new one and `attempt` still the old one.
          reporting={reports && !busy ? { typedText, tab } : null}
        />
      )}
    </div>
  );
}
