"use client";

import { Button } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { useQuery } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { useTranslations } from "next-intl";

import { getJson, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Resume = Schemas["ResumeOut"];

export function ResumePanel({ id, hasFile }: { id: string; hasFile: boolean }) {
  const t = useTranslations("talent");
  const f = useFormat();
  const text = useQuery({
    queryKey: ["resume", id],
    queryFn: async () => (await getJson<Resume>(`/v1/talent/${id}/resume?format=text`)).data,
    retry: false,
  });
  const download = useAction({
    mutationFn: async () => (await getJson<Resume>(`/v1/talent/${id}/resume?format=url`)).data,
    onSuccess: (out) => {
      if (out.url) window.open(out.url, "_blank", "noopener,noreferrer");
    },
  });
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-muted flex items-center gap-2 text-sm">
          <FileText className="size-4" aria-hidden />
          {text.data?.resume_date
            ? t("resumeDated", { date: f.date(text.data.resume_date) })
            : t("resumeText")}
          {text.data ? (
            <span className="num">
              · {t("resumeVersion", { version: text.data.resume_version })}
            </span>
          ) : null}
        </p>
        {hasFile ? (
          <Button
            size="sm"
            variant="outline"
            onClick={() => download.mutate(undefined)}
            disabled={download.isPending}
          >
            <Download aria-hidden />
            {t("downloadResume")}
          </Button>
        ) : null}
      </div>
      {text.isLoading ? <Skeleton className="h-64" /> : null}
      {text.isError || (text.data && !text.data.text) ? (
        <p className="text-muted py-8 text-center text-sm">{t("noResume")}</p>
      ) : null}
      {text.data?.text ? (
        <pre
          dir="auto"
          tabIndex={0}
          aria-label={t("resumeText")}
          className="rounded-control border-line bg-surface-2/50 max-h-[36rem] scrollbar-thin overflow-y-auto border p-4 font-sans text-sm leading-7 whitespace-pre-wrap"
        >
          {text.data.text}
        </pre>
      ) : null}
    </div>
  );
}
