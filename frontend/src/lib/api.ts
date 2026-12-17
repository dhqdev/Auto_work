// Cliente da API do Auto_work. Toda chamada que muda algo leva o cabeçalho X-Autowork
// (o servidor recusa sem ele: outro site aberto no navegador não consegue mandá-lo).

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(method: string, path: string, body?: unknown, isForm = false): Promise<T> {
  const headers: Record<string, string> = { "X-Autowork": "1" };
  let payload: BodyInit | undefined;
  if (body !== undefined) {
    if (isForm) payload = body as FormData;
    else {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
  }
  const response = await fetch(`/api${path}`, { method, headers, body: payload });
  if (!response.ok) {
    let message = `Erro ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") message = data.detail;
      else if (Array.isArray(data?.detail)) message = data.detail.map((item: { msg?: string }) => item.msg).join("; ");
    } catch {
      /* resposta sem JSON */
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T,>(path: string, body: unknown) => request<T>("PUT", path, body),
  del: <T,>(path: string) => request<T>("DELETE", path),
  upload: <T,>(path: string, form: FormData) => request<T>("POST", path, form, true),
};

export const fileUrl = (path: string) => `/api/file?path=${encodeURIComponent(path)}`;

// ------------------------------------------------------------------ tipos

export interface TaskRun {
  id: string;
  kind: string;
  label: string;
  params: Record<string, unknown>;
  origin: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  created_at: string;
  started_at: string;
  finished_at: string;
  result: Record<string, unknown>;
  error: string;
  line_count: number;
  last_line?: string;
  lines?: string[];
  next?: number;
}

export interface MonitorState {
  enabled: boolean;
  interval_minutes: number;
  active_hours: [number, number];
  search: boolean;
  score: boolean;
  apply: boolean;
  last_run: string;
  next_run: string;
  mode: string;
}

export interface Status {
  version: string;
  workspace: string;
  counts: Record<string, number>;
  labels: Record<string, string>;
  total_jobs: number;
  sent_today: number;
  max_per_day: number;
  total_cost: number;
  session_cost: number;
  has_key: boolean;
  has_profile: boolean;
  profile_name: string;
  keywords: string[];
  mode: "review" | "auto" | "dry_run";
  sources_enabled: string[];
  sites_enabled: string[];
  monitor: MonitorState;
  current: TaskRun | null;
  prompts: number;
  busy: boolean;
}

export interface JobSummary {
  id: string;
  source: string;
  title: string;
  company: string;
  location: string;
  remote: boolean;
  region: string;
  url: string;
  apply_url: string;
  salary: string;
  employment_type: string;
  posted_at: string | null;
  found_at: string;
  status: string;
  status_label: string;
  status_reason: string;
  score: number | null;
  verdict: string;
  site: string;
  apply_email: string;
}

export interface Field {
  question: string;
  answer: string;
  kind?: string;
}

export interface Application {
  id: number;
  job_id: string;
  started_at: string;
  finished_at: string | null;
  mode: string;
  status: string;
  status_label?: string;
  reason: string;
  summary: string;
  final_url: string;
  evidence: string;
  screenshot: string;
  resume_path: string;
  cover_letter_path: string;
  steps: number;
  cost_usd: number;
  title: string;
  company: string;
  url: string;
  fields: Field[];
}

export interface JobDetail extends JobSummary {
  description: string;
  score_details: { reasons?: string[]; missing?: string[]; verdict?: string; [key: string]: unknown };
  notes: string;
  applications: Application[];
  documents: { resume: string; cover_letter: string; cover_letter_text: string };
  events: { at: string; kind: string; message: string }[];
}

export interface JobList {
  jobs: JobSummary[];
  total: number;
  tabs: Record<string, number>;
  sources: Record<string, number>;
}

export interface Experience {
  company: string;
  title: string;
  location: string;
  start: string;
  end: string;
  description: string;
  highlights: string[];
  technologies: string[];
}
export interface Education {
  institution: string;
  degree: string;
  field: string;
  start: string;
  end: string;
  status: string;
}
export interface Language {
  language: string;
  level: string;
}
export interface Certification {
  name: string;
  issuer: string;
  year: string;
}
export interface Project {
  name: string;
  description: string;
  url: string;
  technologies: string[];
}

export interface Profile {
  personal: {
    full_name: string;
    first_name: string;
    last_name: string;
    preferred_name: string;
    email: string;
    phone: string;
    phone_country_code: string;
    city: string;
    state: string;
    country: string;
    postal_code: string;
    address: string;
    linkedin: string;
    github: string;
    portfolio: string;
    website: string;
    date_of_birth: string;
    nationality: string;
    pronouns: string;
  };
  headline: string;
  summary: string;
  experience: Experience[];
  education: Education[];
  skills: string[];
  languages: Language[];
  certifications: Certification[];
  projects: Project[];
  preferences: {
    desired_roles: string[];
    seniority: string;
    salary_expectation: string;
    salary_min_monthly_brl: number | null;
    contract_types: string[];
    work_modes: string[];
    willing_to_relocate: boolean;
    willing_to_travel: boolean;
    notice_period: string;
    available_start: string;
    how_did_you_hear: string;
  };
  work_authorization: {
    authorized_countries: string[];
    requires_sponsorship: boolean;
    has_driver_license: boolean;
    driver_license_category: string;
  };
  diversity: { gender: string; ethnicity: string; disability: string; lgbtqia: string; veteran: string };
  documents: { cpf: string; rg: string };
  extra_answers: Record<string, string>;
}

export interface ProfileResponse {
  profile: Profile;
  exists: boolean;
  warnings: string[];
  years_of_experience: number;
}

export interface ImportResult {
  profile: Profile;
  suggested_keywords: string[];
  suggested_locations: string[];
  characters: number;
  cost: number;
  file: string;
}

export interface SourceSettings {
  enabled: boolean;
  companies: string[];
  options: Record<string, string>;
}

export interface SiteSettings {
  enabled: boolean;
  accept_terms_risk: boolean;
  max_results: number;
  easy_apply_only: boolean;
  label: string;
  search_url: string;
  link_pattern: string;
  requires_login: boolean;
}

export interface Settings {
  llm: {
    base_url: string;
    agent_model: string;
    writer_model: string;
    fast_model: string;
    temperature: number;
    timeout_s: number;
    app_title: string;
    max_cost_per_application_usd: number;
  };
  search: {
    keywords: string[];
    locations: string[];
    remote_only: boolean;
    accept_remote: boolean;
    max_age_days: number;
    exclude_keywords: string[];
    exclude_companies: string[];
    max_results_per_source: number;
    requests_per_minute: number;
    cache_minutes: number;
    sources: Record<string, SourceSettings>;
    sites: Record<string, SiteSettings>;
    site_delay_s: [number, number];
  };
  matching: { use_llm: boolean; min_score: number; max_jobs_to_score: number; batch_size: number; auto_approve: boolean };
  documents: { tailor_resume: boolean; cover_letter: boolean; language: "auto" | "pt" | "en" };
  apply: {
    mode: "review" | "auto" | "dry_run";
    max_applications_per_run: number;
    max_applications_per_day: number;
    delay_between_applications_s: [number, number];
    max_steps: number;
    headless: boolean;
    allow_account_creation: boolean;
    interactive: boolean;
  };
  email: {
    imap_host: string;
    imap_port: number;
    address: string;
    folder: string;
    smtp_host: string;
    smtp_port: number;
    sender_name: string;
    apply_by_email: boolean;
  };
  browser: { executable_path: string; profile_dir: string; slow_mo_ms: number };
  monitor: {
    enabled: boolean;
    interval_minutes: number;
    active_hours: [number, number];
    search: boolean;
    score: boolean;
    apply: boolean;
    confirm_timeout_minutes: number;
  };
}

export interface SiteInfo {
  name: string;
  label: string;
  builtin: boolean;
  restricted: boolean;
  requires_login: boolean;
  home: string;
  notes: string;
  tags: string[];
  connected_at: string;
}

export interface SettingsResponse {
  settings: Settings;
  secrets: { openrouter_api_key: boolean; imap_password: boolean; smtp_password: boolean };
  sites: SiteInfo[];
  restricted_hosts: string[];
}

export interface Answer {
  key: string;
  question: string;
  answer: string;
  source: string;
  needs_review: number;
  uses: number;
  updated_at: string;
}

export interface PromptItem {
  id: string;
  kind: "human" | "confirm" | "connect";
  title: string;
  message: string;
  run_id: string;
  job: { id: string; title: string; company: string; url: string } | null;
  fields: Field[];
  created_at: string;
  expires_at: string;
}

export interface Stats {
  daily: { day: string; found: number; sent: number }[];
  sources: Record<string, number>;
  applications: Record<string, number>;
}
