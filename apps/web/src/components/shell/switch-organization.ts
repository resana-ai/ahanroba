/** Only a confirmed switch may take a person away from the current workspace. */
export async function switchOrganization(orgId: string, locale: string): Promise<string | null> {
  try {
    const response = await fetch("/bff/org", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ orgId }),
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok || (await response.json())?.ok !== true) return null;
    // A record or filtered list from the previous company never crosses this boundary.
    return locale === "fa" ? "/fa" : "/";
  } catch {
    return null;
  }
}
