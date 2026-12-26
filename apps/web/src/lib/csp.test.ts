import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, newNonce } from "./csp";

describe("content security policy", () => {
  it("allows only nonce scripts and the identity provider for forms", () => {
    const policy = contentSecurityPolicy("abc", "https://accounts.resana.ai/realm", false);
    expect(policy).toContain("script-src 'self' 'nonce-abc' 'strict-dynamic'");
    expect(policy).not.toContain("unsafe-eval");
    expect(policy).toContain("form-action 'self' https://accounts.resana.ai");
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).toContain("object-src 'none'");
  });

  it("lets the dev server evaluate code and works without an issuer", () => {
    const policy = contentSecurityPolicy("n", undefined, true);
    expect(policy).toContain("'unsafe-eval'");
    expect(policy).toMatch(/form-action 'self'$/);
    expect(policy).toContain("connect-src 'self';");
  });

  it("lets browsers upload straight to object storage", () => {
    const policy = contentSecurityPolicy("n", undefined, false, "https://files.resana.ai/bucket");
    expect(policy).toContain("connect-src 'self' https://files.resana.ai;");
  });

  it("creates a fresh base64 nonce per request", () => {
    const a = newNonce();
    expect(a).toMatch(/^[A-Za-z0-9+/]{22}==$/);
    expect(newNonce()).not.toBe(a);
  });
});
