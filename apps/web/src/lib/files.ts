export async function sha256Hex(file: Blob): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

const UNITS = ["byte", "kilobyte", "megabyte", "gigabyte"] as const;

export type FileSize = { value: string; unit: (typeof UNITS)[number] };

export function fileSize(bytes: number, locale: "en" | "fa" = "en"): FileSize {
  let value = bytes;
  let unit: FileSize["unit"] = "byte";
  for (const larger of UNITS.slice(1)) {
    if (value < 1024) break;
    value /= 1024;
    unit = larger;
  }
  const formatted = new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", {
    maximumFractionDigits: unit === "byte" ? 0 : 1,
  }).format(value);
  return { value: formatted, unit };
}

export function splitList(value: string): string[] {
  return value
    .split(/[,،;\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}
