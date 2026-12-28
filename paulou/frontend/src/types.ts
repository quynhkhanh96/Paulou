// Mirrors backend/api/schemas.py.

export type UnitType = "single" | "liaison_group" | "elision_group";
export type OpType = "match" | "substitution" | "insertion" | "deletion";
// M match, S_near close substitution, S far substitution, D deletion, I insertion (D64).
export type OpKind = "M" | "S_near" | "S" | "D" | "I";

export interface Unit {
  id: string;
  type: UnitType;
  words: string[];
  phonemes: string[];
  ipa: string;
  liaison_consonant: string | null;
  scoring_focus: string;
}

export interface Chunk {
  index: number;
  text: string;
  units: Unit[];
}

// What looks or sounds wrong in a lesson, in the learner's terms (D81). Optional.
export type LessonIssue = "split" | "pronunciation" | "audio";

export type Report = {
  /** The sentence as the learner typed it, before normalization. */
  typed_text: string;
  sentence: Sentence;
  tab: string | null;
  unit_id: string | null;
} & ({ kind: "result"; attempt: Attempt } | { kind: "lesson"; issues: LessonIssue[] });

export interface Sentence {
  sentence_id: string;
  text: string;
  chunks: Chunk[];
  /** False: only the whole sentence can be played (D85). */
  parts_audio: boolean;
}

export interface Op {
  op_type: OpType;
  kind: OpKind;
  near_reasons: string[]; // reason codes, only for S_near
  canonical_phoneme: string | null;
  decoded_phoneme: string | null;
  start_ms: number | null;
  end_ms: number | null;
  score: number | null;
}

export interface UnitResult {
  unit_id: string;
  score: number | null;
  feedback_text: string;
  ops: Op[];
}

export interface Attempt {
  sentence_id: string;
  chunk_index: number | null;
  unit_id: string | null;
  whole_sentence: boolean;
  calibrated: boolean;
  results: UnitResult[];
}

export interface Health {
  status: "warming_up" | "ready" | "error";
  calibrated: boolean;
  detail: string | null;
  /** Whether this server takes reports (D80). */
  reports_enabled: boolean;
}

export type Target =
  | { kind: "chunk"; chunkIndex: number }
  | { kind: "unit"; unitId: string }
  | { kind: "sentence" };
export type Speed = "normal" | "slow";
