"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, GitMerge, LoaderCircle } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ContactStrip, SourceBadges } from "@/components/talent/badges";
import { Link, useRouter } from "@/i18n/navigation";
import { getJson, sendJson, type Schemas } from "@/lib/api/client";
import type { Page } from "@/lib/paged";
import { useAction } from "@/lib/use-api";

type Pair = Schemas["MergeSuggestionOut"];

function Evidence({ id }: { id: string }) {
  const lookup = useQuery({
    queryKey: ["merge-evidence", id],
    queryFn: async () =>
      (await getJson<Page<Schemas["ProvenanceOut"]>>(`/v1/talent/${id}/provenance?limit=2`)).data,
    retry: false,
  });
  const refs =
    lookup.data?.items.flatMap((item) => (item.evidence_ref ? [item.evidence_ref] : [])) ?? [];
  return refs.length ? (
    <bdi className="text-muted text-xs [overflow-wrap:anywhere]">{refs.join(" · ")}</bdi>
  ) : null;
}

function Compare({ pair, close }: { pair: Pair; close: () => void }) {
  const t = useTranslations("talent.duplicates");
  const tc = useTranslations("common");
  const router = useRouter();
  const [keep, setKeep] = useState("");
  const merge = useAction({
    mutationFn: () =>
      sendJson<Schemas["MergeOut"]>("POST", `/v1/talent/${keep}/merge`, {
        other_id: keep === pair.a.id ? pair.b.id : pair.a.id,
        suggestion_id: pair.id,
      }),
    invalidate: [["talent"], ["merge-suggestions"], ["merge-evidence"], ["pools"]],
    success: t("merged"),
    onSuccess: (out) => {
      close();
      router.push(`/talent/${out.survivor_id}`);
    },
  });
  const dismiss = useAction({
    mutationFn: () => sendJson("POST", `/v1/merge-suggestions/${pair.id}/dismiss`),
    invalidate: [["merge-suggestions"]],
    success: t("separate"),
  });
  const busy = merge.isPending || dismiss.isPending;
  return (
    <>
      <p className="text-muted text-sm">{t("explain")}</p>
      <div className="flex flex-wrap gap-2">
        {pair.signals.map(({ kind }) =>
          typeof kind === "string" && t.has(`signals.${kind}`) ? (
            <span className="border-line rounded-md border px-2 py-1 text-xs" key={kind}>
              {t(`signals.${kind}`)}
            </span>
          ) : null,
        )}
      </div>
      <RadioGroup value={keep} onValueChange={setKeep} aria-label={t("keep")}>
        {[pair.a, pair.b].map((person, i) => (
          <div key={person.id} className="flex min-w-0 flex-col gap-2">
            <RadioCard value={person.id}>
              <span className="font-bold">
                <bdi>{person.display_name || t("record", { number: i + 1 })}</bdi>
              </span>
              <span className="text-muted text-xs [overflow-wrap:anywhere]">
                {[person.headline, person.city_label, ...person.skills.slice(0, 4)]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
              <SourceBadges sources={person.sources} />
              <Evidence id={person.id} />
              <ContactStrip
                states={person.contactability}
                reasons={person.contactability_reasons}
                compact
              />
            </RadioCard>
            <Link
              href={`/talent/${person.id}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-9 items-center gap-1.5 self-start text-sm underline underline-offset-4"
            >
              {t("history", { number: i + 1 })}
              <ArrowUpRight className="size-4" aria-hidden />
            </Link>
          </div>
        ))}
      </RadioGroup>
      <DialogFooter>
        <Button variant="ghost" disabled={busy} onClick={close}>
          {tc("cancel")}
        </Button>
        <Button variant="outline" disabled={busy} onClick={() => dismiss.mutate(undefined)}>
          {t("different")}
        </Button>
        <Button disabled={!keep || busy} onClick={() => merge.mutate(undefined)}>
          <GitMerge className="size-4" aria-hidden />
          {t("confirm")}
        </Button>
      </DialogFooter>
    </>
  );
}

export function DuplicateReview() {
  const t = useTranslations("talent.duplicates");
  const tc = useTranslations("common");
  const [open, setOpen] = useState(false);
  const review = useQuery({
    queryKey: ["merge-suggestions"],
    queryFn: async () => (await getJson<Page<Pair>>("/v1/merge-suggestions?limit=1")).data,
    enabled: open,
    retry: false,
  });
  const pair = review.data?.items[0];
  return (
    <>
      <Button variant="outline" onClick={() => setOpen(true)}>
        <GitMerge aria-hidden />
        {t("title")}
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title={t("title")} closeLabel={tc("close")}>
          {review.isFetching ? (
            <LoaderCircle className="mx-auto size-6 animate-spin" aria-label={t("loading")} />
          ) : review.isError ? (
            <Button onClick={() => void review.refetch()}>{tc("retry")}</Button>
          ) : pair ? (
            <Compare pair={pair} key={pair.id} close={() => setOpen(false)} />
          ) : (
            <p className="text-muted text-sm">{t("empty")}</p>
          )}
        </DialogContent>
      </Dialog>
    </>
  );
}
