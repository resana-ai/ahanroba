"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { EmptyState, Skeleton, Stat } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@resana/ui/tabs";
import { Switch } from "@resana/ui/toggles";
import { useQuery } from "@tanstack/react-query";
import {
  Archive,
  Check,
  CircleQuestionMark,
  Database,
  FileSearch,
  FileUser,
  Mail,
  RefreshCcw,
  ShieldCheck,
  Timer,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { QueueSearch, useQueueSearch } from "@/components/queue-search";
import { DateField } from "@/components/date-field";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { ContactStrip, Freshness, SourceBadges } from "@/components/talent/badges";
import { PersonCell } from "@/components/talent/person-cell";
import { useRouter } from "@/i18n/navigation";
import { getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Talent = Schemas["TalentSummary"];
type Summary = {
  records: number;
  provenance_coverage: number;
  lawful_basis: Record<string, number>;
  sources?: Record<string, number>;
  contactability: Record<string, Record<string, number>>;
  unsubscribes_30d?: number;
  complaints_30d?: number;
  unknown_basis: number;
  near_retention: number;
  dsr_open?: number;
  retention_months?: number;
};
type Dsr = {
  id: string;
  kind: string;
  source: string;
  matched: number;
  status: string;
  due_at: string;
  created_at: string;
  completed_at: string | null;
  overdue: boolean;
};

const BASIS_TONE: Record<string, string> = {
  explicit_consent: "bg-success",
  candidate_submitted: "bg-sky",
  applied_to_org: "bg-violet",
  referral_with_consent: "bg-copper",
  unknown: "bg-red-copper",
};
const STATE_TONE: Record<string, string> = {
  allowed: "bg-success",
  one_to_one_only: "bg-sky",
  re_permission_only: "bg-copper",
  blocked: "bg-red-copper",
};
const BASES = [
  "candidate_submitted",
  "applied_to_org",
  "referral_with_consent",
  "explicit_consent",
] as const;

function Distribution({
  data,
  tones,
  label,
}: {
  data: Record<string, number>;
  tones: Record<string, string>;
  label: (key: string) => string;
}) {
  const f = useFormat();
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  if (!total) return null;
  return (
    <div className="flex flex-col gap-3">
      <div
        className="bg-surface-2 flex h-3 overflow-hidden rounded-full"
        role="img"
        aria-label={f.list(Object.entries(data).map(([k, v]) => `${label(k)}: ${v}`))}
      >
        {Object.entries(data).map(([k, v]) => (
          <div
            key={k}
            className={tones[k] ?? "bg-ink-400"}
            style={{ width: `${(v / total) * 100}%` }}
          />
        ))}
      </div>
      <ul className="grid gap-1.5 sm:grid-cols-2">
        {Object.entries(data)
          .sort((a, b) => b[1] - a[1])
          .map(([k, v]) => (
            <li key={k} className="flex items-center justify-between gap-2 text-sm">
              <span className="flex items-center gap-2">
                <span aria-hidden className={`size-2.5 rounded-full ${tones[k] ?? "bg-ink-400"}`} />
                {label(k)}
              </span>
              <span className="num text-muted">
                {f.n(v)} · {f.pct(v / total)}
              </span>
            </li>
          ))}
      </ul>
    </div>
  );
}

function EvidenceDialog({ talent, onClose }: { talent: Talent; onClose: () => void }) {
  const t = useTranslations("compliance.evidence");
  const tb = useTranslations("basis");
  const tc = useTranslations("common");
  const [basis, setBasis] = useState<(typeof BASES)[number]>("candidate_submitted");
  const [evidence, setEvidence] = useState("");
  const [collected, setCollected] = useState("");
  const [note, setNote] = useState("");
  const [notice, setNotice] = useState(false);
  const save = useAction({
    mutationFn: () =>
      sendJson("POST", `/v1/talent/${talent.id}/provenance`, {
        lawful_basis: basis,
        source_type: talent.sources[0] ?? "manual",
        evidence_ref: evidence.trim(),
        collected_at: collected ? new Date(collected).toISOString() : null,
        description: note.trim() || null,
        notice_given: notice,
      }),
    invalidate: [["compliance"], ["talent"]],
    success: t("saved"),
    onSuccess: onClose,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (evidence.trim().length >= 3) save.mutate(undefined);
  };
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={t("title", { name: talent.display_name ?? "" })}
        description={t("hint")}
        closeLabel={tc("close")}
      >
        <form onSubmit={submit} className="flex flex-col gap-4">
          <Field label={t("basis")} htmlFor="ev-basis" required>
            <Select value={basis} onValueChange={(v) => setBasis(v as typeof basis)}>
              <SelectTrigger id="ev-basis">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {BASES.map((b) => (
                  <SelectItem key={b} value={b}>
                    {tb(b)}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </Field>
          <Field label={t("evidence")} htmlFor="ev-ref" hint={t("evidenceHint")} required>
            <Input
              id="ev-ref"
              value={evidence}
              onChange={(e) => setEvidence(e.target.value)}
              minLength={3}
              maxLength={300}
              required
            />
          </Field>
          <Field label={t("collected")} htmlFor="ev-date">
            <DateField
              id="ev-date"
              value={collected}
              onChange={setCollected}
              max={new Date().toISOString().slice(0, 10)}
            />
          </Field>
          <Field label={t("note")} htmlFor="ev-note">
            <Textarea
              id="ev-note"
              rows={2}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={500}
            />
          </Field>
          <label className="flex items-center justify-between gap-3 text-sm">
            {t("notice")}
            <Switch checked={notice} onCheckedChange={setNotice} />
          </label>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              <X aria-hidden />
              {tc("cancel")}
            </Button>
            <Button
              type="submit"
              variant="primary"
              disabled={evidence.trim().length < 3 || save.isPending}
            >
              <Check aria-hidden />
              {tc("save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function RecordsTable({
  items,
  action,
}: {
  items: Talent[];
  action?: (t: Talent) => React.ReactNode;
}) {
  const t = useTranslations("compliance");
  const f = useFormat();
  return (
    <Card className="overflow-x-auto p-0">
      <Table>
        <THead>
          <tr>
            <Th>{t("columns.person")}</Th>
            <Th>{t("columns.source")}</Th>
            <Th>{t("columns.contact")}</Th>
            <Th>{t("columns.lastInteraction")}</Th>
            {action ? <Th>{t("columns.action")}</Th> : null}
          </tr>
        </THead>
        <tbody>
          {items.map((item) => (
            <Tr key={item.id}>
              <Td className="max-w-80">
                <PersonCell person={item} />
              </Td>
              <Td>
                <SourceBadges sources={item.sources} />
              </Td>
              <Td>
                <span className="flex items-center gap-1.5">
                  <ContactStrip
                    states={item.contactability}
                    reasons={item.contactability_reasons}
                    compact
                  />
                  <Freshness age={item.resume_age} warning={item.freshness_warning} />
                </span>
              </Td>
              <Td className="text-muted text-xs whitespace-nowrap">
                {item.last_interaction_at ? f.ago(item.last_interaction_at) : "—"}
              </Td>
              {action ? <Td>{action(item)}</Td> : null}
            </Tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

function UnknownQueue() {
  const t = useTranslations("compliance");
  const [evidenceFor, setEvidenceFor] = useState<Talent | null>(null);
  const list = useQueueSearch<Talent>("unknown");
  const fa = useLocale() === "fa";
  const archive = useAction({
    mutationFn: (ids: string[]) =>
      sendJson<Schemas["BulkOut"]>("POST", "/v1/talent/bulk", {
        talent_ids: ids,
        action: "archive",
      }),
    invalidate: [["compliance"], ["talent"]],
    success: t("archived"),
  });
  const controls = (
    <QueueSearch
      list={list}
      placeholder={fa ? "نام، مهارت، شهر یا منبع" : "Name, skill, city or source"}
    />
  );
  if (!list.items.length)
    return (
      <>
        {controls}
        {!list.loading && !list.error && !list.phrase && !list.back && (
          <EmptyState art="shield" title={t("unknownEmpty")} description={t("unknownEmptyBody")} />
        )}
      </>
    );
  return (
    <>
      {controls}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-muted text-sm">{t("unknownHint")}</p>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              if (
                window.confirm(t("archiveAll", { count: list.items.length }) + (fa ? "؟" : "?"))
              ) {
                archive.mutate(list.items.map((i) => i.id));
              }
            }}
            disabled={archive.isPending}
          >
            <Archive aria-hidden />
            {t("archiveAll", { count: list.items.length })}
          </Button>
        </div>
        <RecordsTable
          items={list.items}
          action={(item) => (
            <Button size="sm" variant="soft" onClick={() => setEvidenceFor(item)}>
              <FileSearch aria-hidden />
              {t("addEvidence")}
            </Button>
          )}
        />
        {evidenceFor ? (
          <EvidenceDialog talent={evidenceFor} onClose={() => setEvidenceFor(null)} />
        ) : null}
      </div>
    </>
  );
}

function RetentionQueue() {
  const t = useTranslations("compliance");
  const router = useRouter();
  const list = useQueueSearch<Talent>("retention");
  const fa = useLocale() === "fa";
  const start = useAction({
    mutationFn: () => sendJson<Schemas["CampaignOut"]>("POST", "/v1/compliance/re-permission"),
    invalidate: [["campaigns"]],
    onSuccess: (c) => router.push(`/campaigns/${c.id}`),
  });
  const controls = (
    <QueueSearch
      list={list}
      placeholder={fa ? "نام، مهارت، شهر یا منبع" : "Name, skill, city or source"}
    />
  );
  if (!list.items.length)
    return (
      <>
        {controls}
        {!list.loading && !list.error && !list.phrase && !list.back && (
          <EmptyState art="shield" title={t("retentionEmpty")} />
        )}
      </>
    );
  return (
    <>
      {controls}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-muted text-sm">
            {t("retentionHint")}{" "}
            {fa
              ? "دامنهٔ کمپین به فیلتر این صفحه محدود نمی‌شود."
              : "The campaign includes all eligible records across pages and ignores this search."}
          </p>
          <Button
            size="sm"
            variant="primary"
            onClick={() => start.mutate(undefined)}
            disabled={start.isPending}
          >
            <RefreshCcw aria-hidden />
            {t("startRePermission")}
          </Button>
        </div>
        <RecordsTable items={list.items} />
      </div>
    </>
  );
}

function DsrList() {
  const t = useTranslations("compliance");
  const f = useFormat();
  const list = useQueueSearch<Dsr>("dsr");
  const fa = useLocale() === "fa";
  const controls = (
    <QueueSearch
      list={list}
      placeholder={fa ? "نوع، وضعیت یا شناسهٔ درخواست" : "Request type, status or ID"}
    />
  );
  if (!list.items.length)
    return (
      <>
        {controls}
        {!list.loading && !list.error && !list.phrase && !list.back && (
          <EmptyState art="shield" title={t("dsrEmpty")} description={t("dsrEmptyBody")} />
        )}
      </>
    );
  return (
    <>
      {controls}
      <Card className="overflow-x-auto p-0">
        <Table>
          <THead>
            <tr>
              <Th>{t("dsr.kind")}</Th>
              <Th>{t("dsr.matched")}</Th>
              <Th>{t("dsr.status")}</Th>
              <Th>{t("dsr.deadline")}</Th>
              <Th>{t("dsr.received")}</Th>
            </tr>
          </THead>
          <tbody>
            {list.items.map((d) => (
              <Tr key={d.id}>
                <Td>{t.has(`dsr.kinds.${d.kind}`) ? t(`dsr.kinds.${d.kind}`) : d.kind}</Td>
                <Td className="num">{f.n(d.matched)}</Td>
                <Td>
                  <Badge
                    tone={d.status === "completed" ? "success" : d.overdue ? "danger" : "copper"}
                  >
                    {t.has(`dsr.statuses.${d.status}`) ? t(`dsr.statuses.${d.status}`) : d.status}
                  </Badge>
                </Td>
                <Td className="text-xs whitespace-nowrap">
                  {d.status === "completed" && d.completed_at ? (
                    <span className="text-muted">
                      {t("dsr.doneAt", { date: f.date(d.completed_at, true) })}
                    </span>
                  ) : (
                    <span className={d.overdue ? "text-danger font-bold" : ""}>
                      <Timer className="me-1 inline size-3.5" aria-hidden />
                      {d.overdue
                        ? t("dsr.overdue", { when: f.ago(d.due_at) })
                        : t("dsr.dueIn", { when: f.ago(d.due_at) })}
                    </span>
                  )}
                </Td>
                <Td className="text-muted text-xs whitespace-nowrap">
                  {f.date(d.created_at, true)}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </>
  );
}

const TABS = ["unknown", "retention", "dsr"] as const;

export function CompliancePage() {
  const t = useTranslations("compliance");
  const requested = useSearchParams().get("tab");
  const tab = TABS.find((x) => x === requested) ?? "unknown";
  const tb = useTranslations("basis");
  const tsrc = useTranslations("source");
  const tcon = useTranslations("contact");
  const locale = useLocale();
  const f = useFormat();
  const { isAdmin } = useSession();
  const summary = useQuery({
    queryKey: ["compliance", "summary"],
    queryFn: async () => (await getJson<Summary>("/v1/compliance/summary")).data,
  });
  const s = summary.data;
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      {summary.isError ? (
        <Button onClick={() => void summary.refetch()}>
          {locale === "fa" ? "تلاش دوباره" : "Retry"}
        </Button>
      ) : summary.isLoading || !s ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="rounded-card h-28" />
          ))}
        </div>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Stat label={t("kpi.records")} value={f.n(s.records)} accent="sky" />
            <Stat
              label={t("kpi.coverage")}
              value={f.pct(s.provenance_coverage, 1)}
              hint={t("kpi.coverageHint")}
              accent="success"
            />
            <Stat
              label={t("kpi.unknown")}
              value={f.n(s.unknown_basis)}
              hint={t("kpi.unknownHint")}
              accent="copper"
            />
            <Stat
              label={t("kpi.nearRetention")}
              value={f.n(s.near_retention)}
              hint={
                s.retention_months
                  ? t("kpi.retentionPolicy", { months: s.retention_months })
                  : undefined
              }
              accent="violet"
            />
            {s.unsubscribes_30d !== undefined ? (
              <Stat
                label={t("kpi.unsubscribes")}
                value={f.n(s.unsubscribes_30d)}
                hint={t("kpi.last30")}
              />
            ) : null}
            {s.complaints_30d !== undefined ? (
              <Stat
                label={t("kpi.complaints")}
                value={f.n(s.complaints_30d)}
                hint={t("kpi.last30")}
              />
            ) : null}
            {s.dsr_open !== undefined ? (
              <Stat
                label={t("kpi.dsrOpen")}
                value={f.n(s.dsr_open)}
                hint={t("kpi.dsrDeadline")}
                accent={s.dsr_open ? "copper" : "success"}
              />
            ) : null}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle icon={<ShieldCheck aria-hidden />}>{t("basisTitle")}</CardTitle>
              </CardHeader>
              <CardContent>
                <Distribution
                  data={s.lawful_basis}
                  tones={BASIS_TONE}
                  label={(k) => (tb.has(k) ? tb(k) : k)}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle icon={<Mail aria-hidden />}>{t("contactTitle")}</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-5">
                {Object.entries(s.contactability).map(([channel, states]) => (
                  <div key={channel} className="flex flex-col gap-2">
                    <p className="text-sm font-bold">{tcon(`channel.${channel}`)}</p>
                    <Distribution
                      data={states}
                      tones={STATE_TONE}
                      label={(k) => tcon(`state.${k}`)}
                    />
                  </div>
                ))}
              </CardContent>
            </Card>
            {s.sources ? (
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle icon={<Database aria-hidden />}>{t("sourcesTitle")}</CardTitle>
                </CardHeader>
                <CardContent>
                  <Distribution
                    data={s.sources}
                    tones={{
                      cv_upload: "bg-sky",
                      spreadsheet: "bg-violet",
                      ats_export: "bg-copper",
                      manual: "bg-ink-400",
                      referral: "bg-success",
                      resana_network: "bg-flow",
                      kadr: "bg-red-copper",
                    }}
                    label={(k) => (tsrc.has(k) ? tsrc(k) : k)}
                  />
                </CardContent>
              </Card>
            ) : null}
          </div>
          {isAdmin ? (
            <Tabs defaultValue={tab} dir={locale === "fa" ? "rtl" : "ltr"}>
              <TabsList className="mb-4">
                <TabsTrigger value="unknown">
                  <CircleQuestionMark
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("tabs.unknown")}
                </TabsTrigger>
                <TabsTrigger value="retention">
                  <ShieldCheck
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("tabs.retention")}
                </TabsTrigger>
                <TabsTrigger value="dsr">
                  <FileUser
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("tabs.dsr")}
                </TabsTrigger>
              </TabsList>
              <TabsContent value="unknown">
                <UnknownQueue />
              </TabsContent>
              <TabsContent value="retention">
                <RetentionQueue />
              </TabsContent>
              <TabsContent value="dsr">
                <DsrList />
              </TabsContent>
            </Tabs>
          ) : (
            <p className="rounded-control bg-surface-2 text-muted px-3 py-2 text-sm">
              {t("viewOnly")}
            </p>
          )}
        </div>
      )}
    </>
  );
}
