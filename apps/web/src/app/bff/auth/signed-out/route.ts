import { type NextRequest, NextResponse } from "next/server";

import { env } from "@/lib/env";
import { LOCALE_COOKIE } from "@/lib/session-names";

export function GET(request: NextRequest) {
  const base = request.cookies.get(LOCALE_COOKIE)?.value === "fa" ? "/fa/login" : "/login";
  return NextResponse.redirect(new URL(`${base}?signed_out=1`, env.publicUrl));
}
