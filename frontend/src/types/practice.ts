export interface F0Point {
  time_ms: number;
  f0_hz: number | null;
  hl_label: string | null;
}

export interface MoraBreakdownItem {
  mora: string;
  index: number;
  expected_hl: string | null;
  detected_hl: string | null;
  is_correct: boolean;
  is_uncertain: boolean;
}

export interface FeedbackDetail {
  main_error: string;
  correction_tip: string;
  example: string;
  encouragement: string;
}

export interface AudioUrls {
  user_url: string | null;
  reference_url: string | null;
}

export interface WordPracticeResult {
  word: string | null;
  reading: string | null;
  score: number | null;
  audio: AudioUrls;
  waveform: { user: number[]; reference: number[] };
  pitch_contour: { user: F0Point[]; reference: F0Point[] };
  mora_breakdown: MoraBreakdownItem[];
  feedback: FeedbackDetail | null;
  skip_reason: string | null;
}

export interface TokenResult {
  surface: string;
  reading: string;
  is_particle: boolean;
  pitch_score: number;
  detected_accent_type: string;
  expected_accent_type: string;
  is_error: boolean;
  context_effect: string;
  feedback_vi: string;
}

export interface ScoreBreakdown {
  intonation_score: number;
  intonation_max: number;
  intonation_feedback: string;
  downstep_score: number;
  downstep_max: number;
  downstep_feedback: string;
  mora_score: number;
  mora_max: number;
  mora_feedback: string;
  model_note: string;
}

export interface SentencePracticeResult {
  sentence: string | null;
  sentence_score: number | null;
  intonation_type: string | null;
  audio: { user_url: string | null; reference_url: string | null };
  pitch_contour: F0Point[];
  tokens: TokenResult[];
  overall_feedback_vi: string | null;
  skip_reason: string | null;
  score_breakdown?: ScoreBreakdown | null;
}

export interface WordItem {
  surface: string;
  reading: string;
  accent_type: string;
  drop_position: number;
  level: string;
}

export interface SentenceItem {
  id: string;
  text: string;
  reading: string;
  level: string;
  sentence_type: string;
  sentence_type_vi: string;
  group: number;
}

export type PracticeStatus =
  | 'PENDING'
  | 'PROCESSING'
  | 'PITCH_COMPLETE'
  | 'SCORING_COMPLETE'
  | 'FEEDBACK_COMPLETE'
  | 'COMPLETED'
  | 'FAILED';
