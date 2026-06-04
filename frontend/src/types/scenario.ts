export interface ScenarioSummary {
  id: string;
  title_vi: string;
  level: string;
  group: 'A' | 'B';
  visual_type: 'map' | 'menu';
  llm_speaks_first: boolean;
  timer_seconds: number | null;
}

export interface SceneIntroItem {
  delay_ms: number;
  text_vi: string;
  action?: string;
}

export interface RuntimeDisplay {
  user_destination: string | null;
  user_starting_point: string | null;
  user_order: string | null;
  map_image: string | null;
  menu_image: string | null;
}

export interface CreateSessionResponse {
  session_id: string;
  scene_intro: SceneIntroItem[];
  llm_opening_line: string | null;
  runtime_display: RuntimeDisplay;
}

export interface OpeningScore {
  score: number;
  feedback_vi: string;
}

export interface TurnFeedback {
  semantic_score: number;
  semantic_ok: boolean;
  semantic_feedback_vi: string;
  prosody_score: number | null;
  prosody_feedback_vi: string;
  low_confidence: boolean;
  sentence_type: 'question' | 'statement';
}

export interface ChatResponse {
  reply: string;
  opening_score: OpeningScore | null;
  session_status: 'active' | 'completed' | 'error';
  timer_expired: boolean;
  turn_feedback: TurnFeedback | null;
}

export interface CriteriaScore {
  criteria: string;
  score: number;
  max_score: number;
  feedback_vi: string;
}

export interface ProsodyTurn {
  turn: number;
  transcript: string;
  sentence_type: 'question' | 'statement';
  method: 'mlp' | 'rule';
  score: number | null;
  confidence: number;
  low_confidence: boolean;
  f0_user: number[];
  f0_reference: number[];
  feedback_vi: string;
}

export interface ProsodyReport {
  overall_prosody_score: number | null;
  confidence: number;
  per_turn: ProsodyTurn[];
  summary_feedback: string;
}

export interface TurnResult {
  turn: number;
  transcript: string;
  expected_transcript: string | null;
  asr_similarity: number | null;
  asr_warning: boolean;
  sentence_type: 'question' | 'statement';
  semantic_score: number | null;
  semantic_ok: boolean | null;
  semantic_feedback_vi: string;
  prosody_score: number | null;
  confidence: number;
  low_confidence: boolean;
  f0_user: number[];
  f0_reference: number[];
  feedback_vi: string;
  reference_source: string | null;
  method: string | null;
  user_audio_url: string | null;
  reference_audio_url: string | null;
  waveform_user: number[];
  waveform_reference: number[];
}

export interface DoneResponse {
  total_score: number;
  conversation_score: number;
  prosody_score: number | null;
  overall_score: number;
  criteria_scores: CriteriaScore[];
  overall_feedback_vi: string;
  prosody_report: ProsodyReport | null;
  per_turn: TurnResult[];
  asr_quality: {
    issues: Array<{
      turn: number;
      expected: string;
      recognized: string;
      message_vi: string;
    }>;
    summary_vi: string;
  } | null;
}

export interface ScenarioResultState {
  result: DoneResponse;
  scenarioTitle: string;
  scenarioId: string;
  sessionId?: string;
}
