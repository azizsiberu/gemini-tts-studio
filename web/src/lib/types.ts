export type Preset = {
  id: string;
  name: string;
  gender: string;
  age_group: string;
  descriptor: string;
  description: string;
  beta: boolean;
  source: string;
  sample_audio_url: string | null;
};

export type Expression = { id: string; name: string; style: string };

export type Mode = {
  id: string;
  name: string;
  description: string;
  default_voice: string;
  default_voice_2: string | null;
  default_expression: string;
  paragraph_gap_ms: number;
  multi_speaker: boolean;
  recommended_model: string;
  recommended_format: string;
  sample_text: string;
  sample_audio_url: string | null;
  builtin: boolean;
  max_text_chars: number;
};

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

export type Usage = {
  prefix?: string;
  name?: string;
  chars_used_today: number;
  chars_remaining: number;
  quota_chars_per_day: number;
  requests_today: number;
  reset_at?: string;
};

export type AuthUser = {
  id: number;
  email: string;
  name: string;
  role: "admin" | "member";
  active: boolean;
  created_at: string;
  last_login_at: string | null;
};

export type PersonalKey = {
  id: number;
  name: string;
  prefix: string;
  active: boolean;
  revoked_at: string | null;
  rate_limit_rpm: number;
  quota_chars_per_day: number;
  chars_used_today: number;
  created_at: string;
  last_used_at: string | null;
};

export type AuthMeResponse = {
  user: AuthUser;
  usage: Usage;
  keys: PersonalKey[];
};

export type AdminUserRow = AuthUser & {
  keys_count: number;
};

export type TtsResult = {
  id: string;
  format: string;
  duration_s: number;
  chars: number;
  chunks: number;
  cached: boolean;
  model: string;
  voice: string | null;
  voice_name: string;
  mode: string | null;
  expression: string | null;
  style_used: string;
  normalized_text: string;
  warnings: string[];
  audio_base64: string;
  quota_remaining: number;
};

export type ApiError = { error: { code: string; message: string } };

export type KeyRow = {
  id: number;
  name: string;
  prefix: string;
  active: boolean;
  revoked_at: string | null;
  rate_limit_rpm: number;
  quota_chars_per_day: number;
  chars_used_today: number;
  script_helper_allowed: boolean;
  created_at: string;
  last_used_at: string | null;
};

export type AdminMode = Mode & {
  style: string;
  style_en: string;
  pause_rules: { pattern: string; replace: string }[];
  normalizer_profile: string;
  chapter_gap_ms: number;
  chunking: string;
  active: boolean;
  max_text_chars: number | null;
};

export type LexEntry = {
  id: number | null;
  term: string;
  replacement: string;
  type: string;
  mode_scope: string;
  case_sensitive: boolean;
  source: string;
};
