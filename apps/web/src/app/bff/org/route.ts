import { type NextRequest, NextResponse } from "next/server";

import { cookieOptions, sameOrigin } from "@/lib/auth";
import { getSession, ORG_COOKIE } from "@/lib/session";

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return NextResponse.json({ error: "forbidden" }, { status: 403 });
  const session = await getSession();
  const { orgId } = (await request.json()) as { orgId?: string };
  if (!session || !orgId || !session.user.orgs.some((o) => o.id === orgId)) {
    return NextResponse.json({ error: "forbidden" }, { status: 403 });
  }
  const response = NextResponse.json({ ok: true });
  response.cookies.set(ORG_COOKIE, orgId, cookieOptions(60 * 60 * 24 * 365));
  return response;
}
