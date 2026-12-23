"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { Archive, Download, Tag, UsersRound, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { ExportDialog } from "@/components/data/export-dialog";
import { useSession } from "@/components/shell/session-context";
import { AddToPoolDialog } from "@/components/talent/add-to-pool";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

import { TagPicker } from "./tags";

type BulkOut = Schemas["BulkOut"];

export function BulkBar({ ids, onClear }: { ids: string[]; onClear: () => void }) {
  const t = useTranslations("talent.bulk");
  const f = useFormat();
  const [pool, setPool] = useState(false);
  const [archive, setArchive] = useState(false);
  const [exporting, setExporting] = useState(false);
  const { isAdmin } = useSession();
  const report = (out: BulkOut) => {
    if (out.failed) toast.warning(t("partial", { ok: out.succeeded, failed: out.failed }));
    else toast.success(t("done", { count: out.succeeded }));
  };
  const run = useAction({
    mutationFn: (body: { action: string; tag_id?: string }) =>
      sendJson<BulkOut>("POST", "/v1/talent/bulk", { talent_ids: ids, ...body }),
    invalidate: [["talent"], ["tags"]],
    onSuccess: (out, vars) => {
      report(out);
      if (vars.action === "archive") {
        setArchive(false);
        onClear();
      }
    },
  });
  return (
    <>
      <div
        role="region"
        aria-label={t("label")}
        className="rounded-card border-line bg-surface/95 shadow-glow sticky bottom-4 z-20 mx-auto mt-4 flex w-fit max-w-full flex-wrap items-center gap-2 border px-3 py-2 backdrop-blur"
      >
        <span className="num px-2 text-sm font-bold" aria-live="polite">
          {t("selected", { count: ids.length, formatted: f.n(ids.length) })}
        </span>
        <Button size="sm" variant="soft" onClick={() => setPool(true)}>
          <UsersRound aria-hidden />
          {t("addToPool")}
        </Button>
        <TagPicker
          trigger={
            <Button size="sm" variant="outline">
              <Tag aria-hidden />
              {t("tag")}
            </Button>
          }
          onPick={(tag) => run.mutate({ action: "tag", tag_id: tag.id })}
        />
        <Button size="sm" variant="outline" onClick={() => setArchive(true)}>
          <Archive aria-hidden />
          {t("archive")}
        </Button>
        {isAdmin ? (
          <Button size="sm" variant="outline" onClick={() => setExporting(true)}>
            <Download aria-hidden />
            {t("export")}
          </Button>
        ) : null}
        <Button size="icon-sm" variant="ghost" onClick={onClear} aria-label={t("clear")}>
          <X aria-hidden />
        </Button>
      </div>
      {exporting ? (
        <ExportDialog open onOpenChange={setExporting} target={{ talent_ids: ids }} />
      ) : null}
      {pool ? (
        <AddToPoolDialog refs={ids} open={pool} onOpenChange={setPool} onDone={onClear} />
      ) : null}
      <Confirm
        open={archive}
        onOpenChange={setArchive}
        title={t("archiveTitle", { count: ids.length })}
        description={t("archiveBody")}
        confirmLabel={t("archive")}
        danger
        pending={run.isPending}
        onConfirm={() => run.mutate({ action: "archive" })}
      />
    </>
  );
}
