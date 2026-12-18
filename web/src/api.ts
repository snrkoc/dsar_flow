/**
 * Calls to the Castrum DPO API (same origin, cookies). Every change sends the CSRF header,
 * read from the castrum_csrf cookie. Errors come back as ApiError with the API's code and
 * its message, already in the user's language.
 */

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const CSRF_COOKIE = "castrum_csrf";
const CSRF_HEADER = "X-CSRF-Token";

export function csrfToken(cookies: string = document.cookie): string {
  for (const part of cookies.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === CSRF_COOKIE) return decodeURIComponent(rest.join("="));
  }
  return "";
}

let language = "en";
/** Language sent with each request, so error messages before sign-in come back in it. */
export function setRequestLanguage(lang: string): void {
  language = lang;
}

async function ensureCsrf(): Promise<string> {
  let token = csrfToken();
  if (!token) {
    await fetch("/api/health", { credentials: "same-origin" }); // hands out the cookie
    token = csrfToken();
  }
  return token;
}

export async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { "Accept-Language": language };
  if (method !== "GET") headers[CSRF_HEADER] = await ensureCsrf();
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = data?.error ?? {};
    throw new ApiError(response.status, error.code ?? "error", error.message ?? response.statusText);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body?: unknown) => request<T>("PUT", path, body ?? {}),
  delete: <T>(path: string) => request<T>("DELETE", path),
};

export interface Organisation {
  id: string;
  name: string;
  role: string;
  via_support: boolean;
}

export interface Me {
  id: string;
  name: string;
  email: string | null;
  language: string;
  platform_admin: boolean;
  castrum_dpo: boolean;
  has_2fa: boolean;
  must_set_up_2fa: boolean;
  recovery_codes_left: number;
  organisations: Organisation[];
}

export interface OrgAccess {
  org_id: string;
  role: string;
  pages: string[];
  menu: Record<string, string[]>;
  /** False for reporters, viewers and the DPO team itself. */
  may_ask_dpo: boolean;
}

export interface AuthStatus {
  accounts_exist: boolean;
  signed_in: boolean;
  /** Set in the browser only: the person signed out (not an expired session). */
  signed_out?: boolean;
}

export interface Step {
  next: "code" | "setup" | "done";
}

export interface TotpSetup {
  secret: string;
  uri: string;
  qr: string;
}

export interface Invitation {
  email: string;
  organisation: string | null;
  inviter: string;
  role: string | null;
  existing_account: boolean;
  needs_password: boolean;
}

// --- Overview pages (api/routes/overview.py) ---------------------------------------------------

export interface OnboardingStep {
  key: string;
  title: string;
  hint: string;
  page: string;
  done: boolean;
  optional: boolean;
}

export interface Onboarding {
  steps: OnboardingStep[];
  done: number;
  total: number;
  complete: boolean;
}

export interface Dashboard {
  organisation: string;
  percent: number;
  in_order: number;
  counted: number;
  counts: { todo: number; check: number; done: number };
  next_step: { text: string; reason: string; page: string };
  urgent: { text: string; countdown: string; page: string; overdue: boolean }[];
  onboarding: Onboarding;
  template_review: { id: number; kind: string; kind_label: string; name: string; hint: string; page: string }[];
  areas: { key: string; title: string; status: string; status_label: string; detail: string; page: string }[];
  recent: { when: string; what: string; who: string }[];
  can_edit: boolean;
}

export interface HomeData {
  organisation: string;
  onboarding: Onboarding;
}

export interface Look {
  fill: string;
  border: string;
  width: number;
  dashed: boolean;
}

export interface RecordLink {
  page: string;
  record: string;
  label: string;
}

export interface MapBox {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  label: string;
  sub: string;
  look: Look;
  pill: { label: string; background: string; ink: string } | null;
}

export interface MapLayout {
  width: number;
  height: number;
  columns: { key: string; title: string; note: string; x: number; w: number }[];
  boxes: MapBox[];
  lines: { d: string; colour: string; width: number; dashed: boolean }[];
  legend: { colour: string; dashed: boolean; label: string }[];
  selected_look: Look;
}

export interface FlowNode {
  id: string;
  column: string;
  column_title: string;
  label: string;
  sub: string;
  flags: string[];
  details: [string, string][];
  linked_title: string;
  linked: string[];
  link: RecordLink | null;
}

export interface FlowFix {
  level: "action" | "check" | "missing";
  level_label: string;
  text: string;
  refs: string[];
  node: string;
  link: RecordLink | null;
}

export interface FlowFilters {
  activity: string;
  category: string;
  only_abroad: boolean;
  only_sensitive: boolean;
  only_flagged: boolean;
}

export interface DataFlow {
  empty: boolean;
  counts: { activities: number; no_safeguard: number; sensitive: number; to_check: number; abroad: number };
  activities: { key: string; label: string }[];
  categories: { key: string; label: string }[];
  applied: FlowFilters;
  total_activities: number;
  shown_activities: number;
  layout: MapLayout | null;
  nodes: FlowNode[];
  fixes: FlowFix[];
  first_selected: string;
}

/** Query string of the map filters, for the page data and the downloads. */
export function flowQuery(filters: Partial<FlowFilters>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === "" ) continue;
    params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}
