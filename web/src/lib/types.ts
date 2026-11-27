export type Health = {
  status: string;
  model: string;
  gemini_configured: boolean;
  gemini_mock: boolean;
  db: string;
  ffmpeg: boolean;
  version: string;
  script_helper_enabled: boolean;
};

export type Preset = {
  id: string;
  name: string;
  gender: string;
  age_group: string;
  descriptor: string;
  beta: boolean;
  blurb: string;
  voice: string;
  sample_audio_url: string | null;
};

export type Expression = { id: string; name: string; style: string };

export type Mode = {
  id: string;
  name: string;
  description: string;
  style: string;
  default_voice: string;
  default_voice_2: string | null;
  default_expression: string;
  paragraph_gap_ms: number;
  chapter_gap_ms: number;
  tempo: string;
  sample_text: string;
  sample_audio_url: string | null;
  multi_speaker: boolean;
  recommended_model: string;
  recommended_format: string;
  normalizer_profile: string;
  builtin: boolean;
  active: boolean;
  chunk_by: string;
};

export type VoicesPayload = {
  presets: Preset[];
  expressions: Expression[];
  models: string[];
  default_model: string;
  prebuilt_voices: string[];
};

export type Usage = {
  prefix: string;
  name: string;
  quota_chars_per_day: number;
  used_chars_today: number;
  remaining_chars: number;
  requests_today: number;
  rate_limit_rpm: number;
  script_helper_allowed: boolean;
};

export type TTSJson = {
  id: string;
  format: string;
  duration_s: number;
  chars: number;
  chunks: number;
  cached: boolean;
  model: string;
  voice: string;
  mode: string | null;
  expression: string | null;
  style_used: string;
  normalized_text: string;
  warnings: string[];
  quota_remaining: number | null;
  audio_base64: string;
};

export type ApiKeyRow = {
  id: number;
  name: string;
  prefix: string;
  active: boolean;
  revoked: boolean;
  rate_limit_rpm: number | null;
  quota_chars_per_day: number | null;
  script_helper_allowed: boolean;
  created_at: string;
  last_used_at: string | null;
  used_chars_today: number;
};

export type LexiconEntry = {
  id: number | null;
  term: string;
  replacement: string;
  type: string;
  mode_scope: string;
  case_sensitive: boolean;
  source: string;
};

export type UsageSummary = {
  today: WindowStat;
  month: WindowStat;
  per_day: DayStat[];
};

export type WindowStat = {
  requests: number;
  tts_chars: number;
  script_chars: number;
  cost_estimate_usd: number;
};

export type DayStat = WindowStat & { date: string; key_id: number | null };

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}
