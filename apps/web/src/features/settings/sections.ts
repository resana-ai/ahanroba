export const SECTIONS = [
  "team",
  "senders",
  "limits",
  "retention",
  "off-limits",
  "templates",
  "webhooks",
  "notifications",
  "companion",
  "billing",
] as const;
export type SettingsSection = (typeof SECTIONS)[number];

export function isSection(value: string): value is SettingsSection {
  return (SECTIONS as readonly string[]).includes(value);
}
