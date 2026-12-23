import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

export type Problem = {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  code?: string;
  errors?: { loc: (string | number)[]; msg: string }[];
  [key: string]: unknown;
};

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem;

  readonly retryAt?: number;

  constructor(
    problem: Problem,
    readonly retrySeconds?: number,
  ) {
    super(problem.detail || problem.title || `HTTP ${problem.status}`);
    this.status = problem.status;
    this.problem = problem;
    if (retrySeconds) this.retryAt = Date.now() + retrySeconds * 1000;
  }

  get slug(): string {
    return this.problem.type?.split("/").pop() ?? "error";
  }
}

const IDEMPOTENT_METHODS = new Set(["POST"]);

function language(): string {
  return typeof document !== "undefined" ? document.documentElement.lang || "en" : "en";
}

function toLogin(): void {
  if (typeof window === "undefined" || /\/login\/?$/.test(window.location.pathname)) return;
  const base = language() === "fa" ? "/fa/login" : "/login";
  const target = new URL(base, window.location.origin);
  target.searchParams.set("next", window.location.pathname + window.location.search);
  window.location.assign(target.toString());
}

async function readProblem(response: Response): Promise<Problem> {
  try {
    const body = (await response.clone().json()) as Problem;
    return { ...body, status: body.status ?? response.status };
  } catch {
    return { type: "about:blank", title: response.statusText || "Error", status: response.status };
  }
}

// openapi-fetch middleware creates a random trace ID even on reads, which
// interferes with Next prerendering. Only logical writes need fresh keys.
export const api = createClient<paths>({
  baseUrl: "/api",
  fetch: async (request) => {
    request.headers.set("Accept-Language", language());
    if (IDEMPOTENT_METHODS.has(request.method) && !request.headers.has("Idempotency-Key")) {
      request.headers.set("Idempotency-Key", crypto.randomUUID());
    }
    return settle(await fetch(request));
  },
});

async function settle(response: Response): Promise<Response> {
  if (response.ok) return response;
  if (response.status === 401) toLogin();
  const after = response.headers.get("Retry-After")?.trim();
  const seconds = response.status === 429 && after && /^\d{1,5}$/.test(after) ? Number(after) : 0;
  throw new ApiError(
    await readProblem(response),
    seconds > 0 && seconds <= 86400 ? seconds : undefined,
  );
}

export async function sendJson<T>(
  method: "POST" | "PATCH" | "PUT" | "DELETE",
  url: string,
  body?: unknown,
  headers?: Record<string, string>,
): Promise<T> {
  const response = await settle(
    await fetch(`/api${url}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        "Accept-Language": language(),
        ...(method === "POST" ? { "Idempotency-Key": crypto.randomUUID() } : {}),
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
  if (response.status === 204 || response.headers.get("content-length") === "0")
    return undefined as T;
  return (await response.json()) as T;
}

export async function getJson<T>(url: string): Promise<{ data: T; etag: string | null }> {
  const response = await settle(
    await fetch(`/api${url}`, { headers: { "Accept-Language": language() } }),
  );
  return { data: (await response.json()) as T, etag: response.headers.get("etag") };
}

export function qs(
  params: Record<string, string | number | boolean | null | undefined | string[]>,
): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => search.append(key, v));
    else search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
