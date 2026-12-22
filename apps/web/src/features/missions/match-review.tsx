"use client";

import { Button } from "@resana/ui/button";
import { Check, CircleHelp, GitCompareArrows, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ChipInput } from "@/components/data/chips";
import { Link } from "@/i18n/navigation";
import { type Schemas, sendJson } from "@/lib/api/client";
import { useAction } from "@/lib/use-api";

type Result = Schemas["MatchReview"];
type Criteria = Pick<Schemas["CriterionReview"], "must_have" | "nice_to_have">;

function Findings({
  title,
  result,
  href,
}: {
  title: string;
  result: Schemas["CriterionReview"];
  href: string;
}) {
  const t = useTranslations("missions.shortlist");
  return (
    <section className="bg-surface rounded-control flex min-w-0 flex-col gap-2 p-3 text-sm">
      <h4 className="font-bold">{title}</h4>
      <span className="text-muted text-xs">
        {t("covered", {
          count: result.covered,
          total: result.must_have.length + result.nice_to_have.length,
        })}
      </span>
      {[...result.must_have, ...result.nice_to_have].map((criterion) => {
        const proof = result.evidence.filter((row) => row.requirement === criterion);
        return (
          <div key={criterion} className="flex min-w-0 flex-col gap-1 break-words">
            <p className="font-medium">
              <bdi>{criterion}</bdi>
              {result.nice_to_have.includes(criterion) ? (
                <span className="text-muted ms-1 text-xs">({t("preferred")})</span>
              ) : null}
            </p>
            {proof.length ? (
              proof.map((row) => (
                <Link
                  key={row.field + row.value}
                  href={href}
                  className="text-accent flex items-start gap-1 text-xs hover:underline"
                >
                  <Check className="size-3.5 shrink-0" aria-hidden />
                  {t(`field.${row.field}`)} · <bdi>{row.value}</bdi>
                </Link>
              ))
            ) : (
              <p className="text-muted flex items-start gap-1 text-xs">
                <CircleHelp className="size-3.5 shrink-0" aria-hidden />
                {t("unverified")}
              </p>
            )}
          </div>
        );
      })}
    </section>
  );
}

export function MatchReview({
  missionId,
  itemId,
  href,
  network,
}: {
  missionId: string;
  itemId: string;
  href: string;
  network: boolean;
}) {
  const t = useTranslations("missions.shortlist");
  const [criteria, setCriteria] = useState<Criteria>();
  const [result, setResult] = useState<Result>();
  const [edited, setEdited] = useState(false);
  const review = useAction({
    mutationFn: (next: Criteria | undefined) =>
      sendJson<Result>("POST", `/v1/missions/${missionId}/shortlist/${itemId}/compare`, next ?? {}),
    onSuccess: (data) => {
      setResult(data);
      setCriteria({ must_have: data.after.must_have, nice_to_have: data.after.nice_to_have });
      setEdited(false);
    },
    onError: () => {
      setResult(undefined);
      setCriteria(undefined);
    },
  });
  if (!criteria || !result) {
    return (
      <div className="flex flex-col items-start gap-1">
        <Button
          size="sm"
          variant="outline"
          disabled={review.isPending}
          onClick={() => review.mutate(undefined)}
        >
          <GitCompareArrows aria-hidden />
          {t("reviewMatch")}
        </Button>
        {network ? <p className="text-muted text-xs">{t("reviewCost")}</p> : null}
      </div>
    );
  }
  return (
    <section className="bg-surface-2 rounded-control grid min-w-0 gap-3 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-bold">{t("reviewMatch")}</h3>
        <Button
          size="sm"
          variant="ghost"
          disabled={review.isPending}
          onClick={() => {
            setCriteria(undefined);
            setResult(undefined);
          }}
        >
          {t("closeReview")}
        </Button>
      </div>
      <p className="text-muted text-xs">{t("reviewHint")}</p>
      {result.charged ? <p>{t("viewCharged")}</p> : null}
      <fieldset disabled={review.isPending} className="grid min-w-0 gap-2">
        <label htmlFor={itemId + "-must"}>{t("required")}</label>
        <ChipInput
          id={itemId + "-must"}
          value={criteria.must_have}
          onChange={(must_have) => {
            setEdited(true);
            setCriteria({ ...criteria, must_have });
          }}
        />
        <label htmlFor={itemId + "-nice"}>{t("preferred")}</label>
        <ChipInput
          id={itemId + "-nice"}
          value={criteria.nice_to_have}
          onChange={(nice_to_have) => {
            setEdited(true);
            setCriteria({ ...criteria, nice_to_have });
          }}
        />
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={
              review.isPending ||
              !edited ||
              (!criteria.must_have.length && !criteria.nice_to_have.length)
            }
            onClick={() => review.mutate(criteria)}
          >
            {t("compare")}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={review.isPending}
            onClick={() => {
              setEdited(false);
              setCriteria({
                must_have: result.before.must_have,
                nice_to_have: result.before.nice_to_have,
              });
              setResult({ ...result, after: result.before });
            }}
          >
            <RotateCcw aria-hidden />
            {t("original")}
          </Button>
        </div>
      </fieldset>
      <div aria-live="polite" className="grid gap-2 sm:grid-cols-2">
        <Findings title={t("approvedBrief")} result={result.before} href={href} />
        {edited ? (
          <p className="text-muted p-3 text-xs">{t("comparePending")}</p>
        ) : (
          <Findings title={t("trial")} result={result.after} href={href} />
        )}
      </div>
    </section>
  );
}
