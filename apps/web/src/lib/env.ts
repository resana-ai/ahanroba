import "server-only";

function required(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required environment variable ${name}`);
  return value;
}

export const env = {
  get apiInternalUrl() {
    return required("API_INTERNAL_URL");
  },
  get oidcIssuer() {
    return required("OIDC_ISSUER");
  },
  get oidcInternalUrl() {
    return process.env.OIDC_INTERNAL_URL || required("OIDC_ISSUER");
  },
  get oidcClientId() {
    return required("OIDC_CLIENT_ID");
  },
  get publicUrl() {
    return required("PUBLIC_URL");
  },
  get storagePublicUrl() {
    return process.env.STORAGE_PUBLIC_URL;
  },
  get hireCoreUrl() {
    const raw = process.env.RESANA_HIRE_CORE_URL ?? "";
    return /^https?:\/\//.test(raw) ? raw.replace(/\/+$/, "") : null;
  },
  get secureCookies() {
    return process.env.COOKIE_SECURE !== "false";
  },
};
