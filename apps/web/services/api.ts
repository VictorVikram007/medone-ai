// Thin fetch wrapper for the Django REST backend.
//
// - Base URL from VITE_API_URL, defaulting to the local dev backend.
// - Attaches `Authorization: Bearer <clerk-token>` for authenticated calls.
//   The bearer is obtained from a registered async token getter (Clerk's
//   session token) — see setTokenGetter / <ApiTokenBridge/>. No tokens are
//   persisted client-side; Clerk owns the session.
// - Sends JSON by default; passes FormData through untouched (so the browser
//   sets the multipart boundary) for credential file uploads.
// - On 401 we surface an ApiError; Clerk will re-prompt for authentication.
//
// The server speaks camelCase on the wire (djangorestframework-camel-case),
// so request/response bodies use camelCase keys throughout.

// A server address saved on the device (Settings → Server address) wins, so an
// installed Android build can follow the laptop to a new Wi-Fi/hotspot without
// a rebuild. Changing it reloads the app, so reading it once at startup is enough.
const SERVER_KEY = 'medicai.apiBase';
const savedBase = (() => { try { return localStorage.getItem(SERVER_KEY) || ''; } catch { return ''; } })();
const API_BASE: string =
  savedBase || ((import.meta as any).env?.VITE_API_URL ?? 'http://localhost:8000/api');

/** Normalise "192.168.137.1" / "http://host:8000" / ".../api/" to "http://host:8000/api". */
export function normaliseServer(input: string): string {
  let s = input.trim().replace(/\/+$/, '');
  if (!s) return '';
  if (!/^https?:\/\//i.test(s)) s = `http://${s}`;
  if (!/:\d+(\/|$)/.test(s.replace(/^https?:\/\//i, ''))) s = s.replace(/^(https?:\/\/[^/]+)/i, '$1:8000');
  return /\/api$/i.test(s) ? s : `${s}/api`;
}

export function getServer(): string { return API_BASE; }

/** Save (or clear, with '') the device's server address and reload. */
export function setServer(input: string): void {
  try {
    const v = normaliseServer(input);
    if (v) localStorage.setItem(SERVER_KEY, v); else localStorage.removeItem(SERVER_KEY);
  } catch { /* private mode */ }
  location.reload();
}

// Async token getter registered by <ApiTokenBridge/> (Clerk's getToken). Until
// it is registered, authenticated calls send no bearer — the backend's Clerk
// auth treats a missing header as anonymous (AllowAny routes still work).
type TokenGetter = () => Promise<string | null>;
let tokenGetter: TokenGetter | null = null;

export function setTokenGetter(fn: TokenGetter | null): void {
  tokenGetter = fn;
}

// Resolve the current Clerk session token (or null) via the registered getter.
// Screens that talk to a backend directly (rather than through apiFetch) use
// this instead of reading a stale localStorage token — Clerk owns the session.
export async function getAuthToken(): Promise<string | null> {
  if (!tokenGetter) return null;
  try {
    return await tokenGetter();
  } catch {
    return null;
  }
}

// Prototype demo mode (VITE_DEMO_MODE=true): no public site, no sign-in. The
// backend (DEMO_MODE, DEBUG only) treats token-less requests as the seeded demo
// account named by the X-Demo-Role header.
export const DEMO_MODE = (import.meta as any).env?.VITE_DEMO_MODE === 'true';
export type DemoRole = 'patient' | 'doctor' | 'pharmacy' | 'admin';
let demoRole: DemoRole = (() => {
  try { return (localStorage.getItem('medicai.demoRole') as DemoRole) || 'patient'; } catch { return 'patient'; }
})();
export function getDemoRole(): DemoRole {
  return demoRole;
}
export function setDemoRole(role: DemoRole): void {
  demoRole = role;
  try { localStorage.setItem('medicai.demoRole', role); } catch { /* private mode */ }
}

// Headers that authenticate a raw fetch: Clerk bearer, or the demo role.
// null = not authenticated (no session and not in demo mode).
export async function authHeaders(): Promise<Record<string, string> | null> {
  const token = await getAuthToken();
  if (token) return { Authorization: `Bearer ${token}` };
  return DEMO_MODE ? { 'X-Demo-Role': demoRole } : null;
}

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, data: unknown, message?: string) {
    super(message || `Request failed with status ${status}`);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export interface ApiFetchOptions {
  method?: string;
  // Plain object → JSON body; FormData → multipart (content-type auto).
  body?: unknown;
  // Attach the bearer token (default true). Set false for public calls.
  auth?: boolean;
  headers?: Record<string, string>;
}

async function parse<T>(res: Response): Promise<T> {
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    throw new ApiError(res.status, data);
  }
  return data as T;
}

export async function apiFetch<T = unknown>(
  path: string,
  opts: ApiFetchOptions = {},
): Promise<T> {
  const { method = 'GET', body, auth = true, headers = {} } = opts;

  const isForm =
    typeof FormData !== 'undefined' && body instanceof FormData;

  // Resolve the Clerk session token (plain getToken(), no JWT template).
  let access: string | null = null;
  if (auth && tokenGetter) {
    try {
      access = await tokenGetter();
    } catch {
      access = null;
    }
  }

  const h: Record<string, string> = { Accept: 'application/json', ...headers };
  let payload: BodyInit | undefined;
  if (body !== undefined && body !== null) {
    if (isForm) {
      payload = body as FormData; // browser sets multipart boundary
    } else {
      h['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
  }
  if (auth && access) h['Authorization'] = `Bearer ${access}`;
  else if (auth && DEMO_MODE) h['X-Demo-Role'] = demoRole;

  const res = await fetch(`${API_BASE}${path}`, { method, headers: h, body: payload });
  return parse<T>(res);
}

export { API_BASE };
