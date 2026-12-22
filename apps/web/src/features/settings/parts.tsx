"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Lock } from "lucide-react";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

export function Section({
  title,
  description,
  children,
  actions,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <CardTitle>{title}</CardTitle>
          {description ? <p className="text-muted text-sm">{description}</p> : null}
        </div>
        {actions}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">{children}</CardContent>
    </Card>
  );
}

export function ReadOnlyNote() {
  const t = useTranslations("settings");
  return (
    <p className="rounded-control bg-surface-2 text-muted flex items-center gap-2 px-3 py-2 text-xs">
      <Lock className="size-3.5" aria-hidden />
      {t("readOnly")}
    </p>
  );
}

export function Row({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="border-line flex flex-col gap-2 border-b pb-4 last:border-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex flex-col gap-0.5">
        <label htmlFor={htmlFor} className="text-sm font-medium">
          {label}
        </label>
        {hint ? <p className="text-muted text-xs">{hint}</p> : null}
      </div>
      <div className="shrink-0 sm:w-64">{children}</div>
    </div>
  );
}
