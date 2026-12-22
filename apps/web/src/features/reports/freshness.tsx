"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Stat } from "@resana/ui/feedback";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { CircleCheck, Database, FileText, Layers, Mail } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import { useFormat } from "@/lib/format";

type Bucket = { bucket: string; records: number };
type FieldShare = { field: string; records: number; share: number | null };
type PoolRow = {
  pool_id: string;
  name: string;
  members: number;
  quiet: number;
  share: number | null;
};
type SourceRow = { source: string; records: number; quiet: number; share: number | null };

export type FreshnessData = {
  kind: "freshness";
  as_of: string;
  quiet_days: number;
  total: number;
  quiet: { records: number; share: number | null };
  resume_age: Bucket[];
  last_contact: Bucket[];
  completeness: FieldShare[];
  pools: PoolRow[];
  sources: SourceRow[];
};

export const QUIET_BUCKETS: ReadonlySet<string> = new Set(["d365", "older", "never"]);
const IN_TOUCH = "bg-sky-700 dark:bg-[#1c9bd8]";
const QUIET = "bg-copper-700 dark:bg-[#dd6f24]";

export function countOf(buckets: Bucket[], names: string[]): number {
  return buckets.filter((b) => names.includes(b.bucket)).reduce((sum, b) => sum + b.records, 0);
}

export function shareOf(part: number, total: number): number | null {
  return total > 0 ? part / total : null;
}

function Meter({ share, tone }: { share: number | null; tone: string }) {
  const width = Math.min(100, Math.max(0, (share ?? 0) * 100));
  return (
    <span aria-hidden className="bg-surface-2 block h-2.5 min-w-12 overflow-hidden rounded-[4px]">
      <span
        className={cn("block h-full rounded-e-[4px]", tone)}
        style={{ width: `${width}%`, minWidth: width > 0 ? 2 : 0 }}
      />
    </span>
  );
}

function ShareRow({
  label,
  records,
  share,
  tone,
}: {
  label: string;
  records: number;
  share: number | null;
  tone: string;
}) {
  const f = useFormat();
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 text-sm sm:grid-cols-[9.5rem_minmax(0,1fr)_auto]">
      <span className="truncate">{label}</span>
      <span className="col-span-2 row-start-2 sm:col-span-1 sm:row-start-auto">
        <Meter share={share} tone={tone} />
      </span>
      <span className="num flex items-baseline justify-end gap-2 whitespace-nowrap">
        <span className="font-medium">{f.n(records)}</span>
        <span className="text-muted w-10 text-end text-xs">
          {share == null ? "—" : f.pct(share)}
        </span>
      </span>
    </li>
  );
}

function Legend({ items }: { items: { label: string; tone: string }[] }) {
  return (
    <ul className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span aria-hidden className={cn("size-2.5 rounded-[3px]", item.tone)} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

function QuietCell({ quiet, share }: { quiet: number; share: number | null }) {
  const f = useFormat();
  return (
    <span className="flex items-center gap-3">
      <span className="num w-10 shrink-0">{share == null ? "—" : f.pct(share)}</span>
      <span className="hidden w-24 shrink-0 sm:block">
        <Meter share={quiet > 0 ? share : 0} tone={QUIET} />
      </span>
    </span>
  );
}

export function FreshnessReport({ data, canOpen }: { data: FreshnessData; canOpen: boolean }) {
  const t = useTranslations("reports.freshness");
  const tsrc = useTranslations("source");
  const f = useFormat();
  const stale = countOf(data.resume_age, ["stale"]);
  const undated = countOf(data.resume_age, ["none"]);
  const reachable = data.completeness.find((c) => c.field === "contact");
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Stat label={t("tiles.records")} value={f.n(data.total)} accent="sky" />
        <Stat
          label={t("tiles.quiet", { days: f.n(data.quiet_days) })}
          value={f.n(data.quiet.records)}
          hint={
            data.quiet.share == null ? null : (
              <>
                {t("ofBank", { pct: f.pct(data.quiet.share) })}
                {canOpen && data.quiet.records > 0 ? (
                  <>
                    {" · "}
                    <Link
                      href="/talent?activity=quiet"
                      className="text-accent underline underline-offset-4"
                    >
                      {t("seeThem")}
                    </Link>
                  </>
                ) : null}
              </>
            )
          }
          accent="copper"
        />
        <Stat
          label={t("tiles.staleCv")}
          value={f.n(stale)}
          hint={undated > 0 ? t("tiles.undated", { count: undated, value: f.n(undated) }) : null}
          accent="violet"
        />
        <Stat
          label={t("tiles.reachable")}
          value={reachable?.share == null ? "—" : f.pct(reachable.share)}
          hint={reachable ? t("tiles.withContact", { value: f.n(reachable.records) }) : null}
          accent="success"
        />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle icon={<FileText aria-hidden />}>{t("cvTitle")}</CardTitle>
            <p className="text-muted text-sm">{t("cvHint")}</p>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-3" data-chart="cv-age">
              {data.resume_age.map((b) => (
                <ShareRow
                  key={b.bucket}
                  label={t(`cv.${b.bucket}`)}
                  records={b.records}
                  share={shareOf(b.records, data.total)}
                  tone={IN_TOUCH}
                />
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle icon={<Mail aria-hidden />}>{t("contactTitle")}</CardTitle>
            <p className="text-muted text-sm">{t("contactHint", { days: f.n(data.quiet_days) })}</p>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ul className="flex flex-col gap-3" data-chart="last-contact">
              {data.last_contact.map((b) => (
                <ShareRow
                  key={b.bucket}
                  label={t(`contact.${b.bucket}`)}
                  records={b.records}
                  share={shareOf(b.records, data.total)}
                  tone={QUIET_BUCKETS.has(b.bucket) ? QUIET : IN_TOUCH}
                />
              ))}
            </ul>
            <Legend
              items={[
                { label: t("legend.inTouch"), tone: IN_TOUCH },
                { label: t("legend.quiet"), tone: QUIET },
              ]}
            />
          </CardContent>
        </Card>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle icon={<CircleCheck aria-hidden />}>{t("completeTitle")}</CardTitle>
            <p className="text-muted text-sm">{t("completeHint")}</p>
          </CardHeader>
          <CardContent>
            <ul className="flex flex-col gap-3" data-chart="completeness">
              {data.completeness.map((c) => (
                <ShareRow
                  key={c.field}
                  label={t(`field.${c.field}`)}
                  records={c.records}
                  share={c.share}
                  tone={IN_TOUCH}
                />
              ))}
            </ul>
          </CardContent>
        </Card>
        <Card className="p-0">
          <CardHeader>
            <CardTitle icon={<Database aria-hidden />}>{t("sourcesTitle")}</CardTitle>
            <p className="text-muted text-sm">{t("sourcesHint")}</p>
          </CardHeader>
          <Table aria-label={t("sourcesTitle")}>
            <THead>
              <tr>
                <Th>{t("columns.source")}</Th>
                <Th>{t("columns.records")}</Th>
                <Th>{t("columns.quiet")}</Th>
                <Th>{t("columns.quietShare")}</Th>
              </tr>
            </THead>
            <tbody className="[&_tr:last-child>td]:border-b-0">
              {data.sources.map((r) => (
                <Tr key={r.source}>
                  <Td className="font-medium">{tsrc.has(r.source) ? tsrc(r.source) : r.source}</Td>
                  <Td className="num">{f.n(r.records)}</Td>
                  <Td className="num">{f.n(r.quiet)}</Td>
                  <Td>
                    <QuietCell quiet={r.quiet} share={r.share} />
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Card>
      </div>
      {data.pools.length ? (
        <Card className="p-0">
          <CardHeader>
            <CardTitle icon={<Layers aria-hidden />}>{t("poolsTitle")}</CardTitle>
            <p className="text-muted text-sm">{t("poolsHint")}</p>
          </CardHeader>
          <Table aria-label={t("poolsTitle")}>
            <THead>
              <tr>
                <Th>{t("columns.pool")}</Th>
                <Th>{t("columns.members")}</Th>
                <Th>{t("columns.quiet")}</Th>
                <Th>{t("columns.quietShare")}</Th>
              </tr>
            </THead>
            <tbody className="[&_tr:last-child>td]:border-b-0">
              {data.pools.map((r) => (
                <Tr key={r.pool_id}>
                  <Td>
                    <Link
                      href={`/pools/${r.pool_id}`}
                      className="hover:text-accent font-medium hover:underline"
                    >
                      <bdi>{r.name}</bdi>
                    </Link>
                  </Td>
                  <Td className="num">{f.n(r.members)}</Td>
                  <Td className="num">{f.n(r.quiet)}</Td>
                  <Td>
                    <QuietCell quiet={r.quiet} share={r.share} />
                  </Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        </Card>
      ) : null}
    </div>
  );
}
