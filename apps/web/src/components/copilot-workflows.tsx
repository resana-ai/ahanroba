"use client";

import { ArrowUpRight, PanelsTopLeft } from "lucide-react";
import { reviewHref } from "@/lib/copilot-link";

type Props = {
  endpoint: string | null;
  org?: string | null;
  locale: string;
};

/** Only user navigation is allowed here. Core requires a separate review and run. */
export function CopilotWorkflows({ endpoint, org, locale }: Props) {
  const fa = locale === "fa";
  const primary = reviewHref(endpoint, org, locale, "ahanroba_pools");
  const secondary = reviewHref(endpoint, org, locale, "channel_review");
  if (!primary || !secondary) return null;
  const action =
    "inline-flex items-center justify-between gap-2 rounded-lg border border-line px-3 py-2 text-sm hover:bg-surface focus-visible:outline-2";
  return (
    <section
      aria-label="Resana Copilot"
      className="border-line flex flex-wrap items-center gap-3 border-y py-4"
    >
      <div className="min-w-0 grow basis-64">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <PanelsTopLeft size={17} strokeWidth={1.5} aria-hidden />
          {fa ? "مرور مسیرهای جذب با دستیار رسانا" : "Sourcing review with Resana Copilot"}
        </h2>
        <p className="text-muted mt-1 text-xs leading-6">
          {fa
            ? "مرور موقعیت‌های کادر، فرصت‌های معرّف و بانک‌های آهنربا. اجرا فقط با تأیید شما در هسته."
            : "Check Kadr jobs, Moaref openings and Ahanroba pools in order. Review in Core before running."}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <a className={action} href={primary} target="_blank" rel="noopener noreferrer">
          {fa ? "مرور بانک‌ها" : "Inspect pools"}
          <ArrowUpRight size={15} aria-hidden />
        </a>
        <a className={action} href={secondary} target="_blank" rel="noopener noreferrer">
          {fa ? "مقایسهٔ سه مسیر" : "Compare channels"}
          <ArrowUpRight size={15} aria-hidden />
        </a>
      </div>
    </section>
  );
}
