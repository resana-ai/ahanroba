import { validSegments } from "@/lib/route-segments";
import { type NextRequest, NextResponse } from "next/server";

import { clearTokens, sameOrigin, type Tokens, writeTokens } from "@/lib/auth";
import { env } from "@/lib/env";
import { refreshTokens } from "@/lib/oidc";
import { ORG_COOKIE, REFRESH_COOKIE, SESSION_COOKIE } from "@/lib/session-names";

const ROUTES: {
  method: "GET" | "POST";
  pattern: RegExp;
  target: (match: RegExpMatchArray) => string;
  timeout: number;
}[] = [
  { method: "POST", pattern: /^runs$/, target: () => "/platform/v1/copilot/runs", timeout: 20_000 },
  {
    method: "GET",
    pattern: /^runs\/([A-Za-z0-9_-]{1,64})$/,
    target: (match) => `/platform/v1/copilot/runs/${match[1]}`,
    timeout: 15_000,
  },
  {
    method: "POST",
    pattern: /^runs\/([A-Za-z0-9_-]{1,64})\/decisions$/,
    target: (match) => `/platform/v1/copilot/runs/${match[1]}/decisions`,
    timeout: 20_000,
  },
  { method: "POST", pattern: /^assist$/, target: () => "/platform/v1/ai/assist", timeout: 70_000 },
  { method: "POST", pattern: /^refine$/, target: () => "/platform/v1/ai/refine", timeout: 70_000 },
  {
    method: "POST",
    pattern: /^classify$/,
    target: () => "/platform/v1/ai/classify",
    timeout: 70_000,
  },
];
const LIMIT = 40_000;

function problem(status: number, title: string): NextResponse {
  return new NextResponse(JSON.stringify({ type: "about:blank", title, status }), {
    status,
    headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" },
  });
}

async function handle(request: NextRequest, { params }: { params: Promise<{ path: string[] }> }) {
  if (!env.hireCoreUrl) return problem(404, "Not found");
  const { path } = await params;
  if (!validSegments(path)) return problem(404, "Not found");
  const joined = path.join("/");
  let match: RegExpMatchArray | null = null;
  const route = ROUTES.find((candidate) => {
    if (candidate.method !== request.method) return false;
    match = joined.match(candidate.pattern);
    return match !== null;
  });
  if (!route || !match) return problem(404, "Not found");
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: string | undefined;
  if (request.method === "POST") {
    if (!sameOrigin(request)) return problem(403, "Cross-site request refused");
    if (!(request.headers.get("content-type") ?? "").startsWith("application/json"))
      return problem(415, "JSON only");
    body = await request.text();
    if (body.length > LIMIT) return problem(413, "Request too large");
    headers["Content-Type"] = "application/json";
  }
  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  let token = request.cookies.get(SESSION_COOKIE)?.value ?? null;
  let renewed: Tokens | null = null;
  if (!token && refresh) {
    renewed = await refreshTokens(refresh);
    token = renewed?.access_token ?? null;
  }
  if (!token) {
    const response = problem(401, "Sign in first");
    if (refresh) clearTokens(response);
    return response;
  }
  headers.Authorization = `Bearer ${token}`;
  const org = request.cookies.get(ORG_COOKIE)?.value;
  if (org) headers["X-Resana-Org"] = org;
  try {
    const upstream = await fetch(`${env.oidcInternalUrl}${route.target(match)}`, {
      method: request.method,
      headers,
      ...(body === undefined ? {} : { body }),
      cache: "no-store",
      signal: AbortSignal.timeout(route.timeout),
    });
    const response = new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
      },
    });
    if (renewed) writeTokens(response, renewed);
    return response;
  } catch {
    const response = problem(504, "Resana Core did not answer in time");
    if (renewed) writeTokens(response, renewed);
    return response;
  }
}

export { handle as GET, handle as POST };
