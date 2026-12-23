"use client";

import { AiInsight } from "@resana/ui/ai";
import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Avatar, EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@resana/ui/menu";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@resana/ui/tabs";
import { useQuery } from "@tanstack/react-query";
import {
  Archive,
  ArrowRight,
  Ban,
  Briefcase,
  CalendarClock,
  FileText,
  GitMerge,
  History,
  Layers,
  MapPin,
  MessageSquareText,
  MoreHorizontal,
  NotebookPen,
  Pencil,
  PhoneCall,
  RotateCcw,
  Route,
  Send,
  ShieldAlert,
  ShieldCheck,
  Tag,
  UserRound,
  UsersRound,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Confirm } from "@/components/data/confirm";
import { AddToPoolDialog } from "@/components/talent/add-to-pool";
import { ContactState, Freshness, SourceBadges } from "@/components/talent/badges";
import { useSession } from "@/components/shell/session-context";
import { Link } from "@/i18n/navigation";
import { LoadMore } from "@/components/data/load-more";
import { ApiError, getJson, qs, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { type Page, usePaged } from "@/lib/paged";
import { useAction } from "@/lib/use-api";

import { ContactsCard } from "./contacts-card";
import { EditTalentDialog } from "./edit-talent";
import { InteractionDialog } from "./interaction";
import { KadrCard } from "./kadr-card";
import { KadrDialog } from "./kadr-dialog";
import { MessageDialog } from "./message";
import { NotesPanel } from "./notes";
import { ResumePanel } from "./resume";
import { TagBadge, TagPicker } from "./tags";
import { TimelinePanel } from "./timeline";

type Talent = Schemas["TalentOut"];

function Section({
  title,
  children,
  className,
}: {
  title: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("flex flex-col gap-2", className)}>
      <h3 className="text-muted text-sm font-bold">{title}</h3>
      {children}
    </section>
  );
}

function ProfilePanel({ talent }: { talent: Talent }) {
  const t = useTranslations("talent");
  const experiences = talent.experiences as {
    title?: string;
    company?: string;
    from?: string;
    to?: string;
    current?: boolean;
  }[];
  const empty =
    !talent.summary &&
    !talent.skills.length &&
    !experiences.length &&
    !talent.education.length &&
    !talent.industries.length;
  if (empty) return <p className="text-muted py-8 text-center text-sm">{t("profileEmpty")}</p>;
  return (
    <div className="flex flex-col gap-6">
      {talent.summary ? (
        <Section title={t("summary")}>
          <p className="text-sm leading-7 text-pretty whitespace-pre-line">{talent.summary}</p>
        </Section>
      ) : null}
      {talent.skills.length ? (
        <Section title={t("skills")}>
          <ul className="flex flex-wrap gap-1.5">
            {talent.skills.map((s) => (
              <li
                key={s}
                className="latin bg-sky/10 dark:text-sky rounded-full px-2.5 py-1 text-xs font-medium text-sky-700"
              >
                {s}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {experiences.length ? (
        <Section title={t("experience")}>
          <ol className="border-line relative flex flex-col gap-4 border-s ps-5">
            {experiences.map((e, i) => (
              <li key={`${e.company}-${i}`} className="relative">
                <span
                  aria-hidden
                  className={cn(
                    "border-surface absolute -start-[1.6rem] top-1.5 size-2.5 rounded-full border-2",
                    e.current ? "bg-flow" : "bg-ink-400",
                  )}
                />
                <p className="text-sm font-bold">{e.title || "—"}</p>
                <p className="text-muted text-sm">
                  {e.company}
                  {e.from || e.to ? (
                    <span className="num ms-2 text-xs">
                      {e.from ?? ""} – {e.current ? t("present") : (e.to ?? "")}
                    </span>
                  ) : null}
                </p>
              </li>
            ))}
          </ol>
        </Section>
      ) : null}
      {talent.education.length ? (
        <Section title={t("education")}>
          <ul className="flex flex-col gap-1 text-sm">
            {talent.education.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </Section>
      ) : null}
      {talent.industries.length ? (
        <Section title={t("industries")}>
          <ul className="flex flex-wrap gap-1.5">
            {talent.industries.map((s) => (
              <li key={s}>
                <Badge tone="violet">{s}</Badge>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {talent.links.length ? (
        <Section title={t("links")}>
          <ul className="flex flex-col gap-1 text-sm">
            {talent.links.map((l) => (
              <li key={l} className="latin truncate" dir="ltr">
                {l}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </div>
  );
}

function ContactabilityCard({ talent }: { talent: Talent }) {
  const t = useTranslations("talent");
  const tcon = useTranslations("contact");
  const f = useFormat();
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<ShieldCheck aria-hidden />}>{t("contactability")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {talent.contactability_detail.length === 0 ? (
          <ContactState state="blocked" reason="no_contact_point" />
        ) : null}
        {talent.contactability_detail.map((c) => (
          <div key={c.channel} className="flex flex-col gap-1">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-medium">{tcon(`channel.${c.channel}`)}</span>
              <ContactState state={c.state} />
            </div>
            <p className="text-muted text-xs">
              {tcon.has(`reason.${c.reason}`) ? tcon(`reason.${c.reason}`) : c.reason}
            </p>
          </div>
        ))}
        {talent.snooze_until ? (
          <p className="rounded-control bg-copper/10 text-copper-700 dark:text-copper flex items-center gap-1.5 px-2 py-1.5 text-xs">
            <CalendarClock className="size-3.5" aria-hidden />
            {t("snoozedUntil", { date: f.date(talent.snooze_until) })}
          </p>
        ) : null}
        {talent.retention_until ? (
          <p className="text-muted text-xs">
            {t("retentionUntil", { date: f.date(talent.retention_until) })}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

type Evidence = Talent["provenance"][number];

function EvidenceItem({ p }: { p: Evidence }) {
  const t = useTranslations("talent");
  const tsrc = useTranslations("source");
  const tb = useTranslations("basis");
  const f = useFormat();
  return (
    <li
      className={cn(
        "rounded-control border-line bg-surface-2/40 border p-3 text-sm",
        p.superseded_by && "opacity-70",
      )}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold">
          {tsrc.has(p.source_type) ? tsrc(p.source_type) : p.source_type}
        </span>
        <span className="flex items-center gap-1">
          <Badge
            tone={p.superseded_by ? "neutral" : p.lawful_basis === "unknown" ? "danger" : "success"}
            className={cn(p.superseded_by && "line-through")}
          >
            {tb.has(p.lawful_basis) ? tb(p.lawful_basis) : p.lawful_basis}
          </Badge>
          {p.superseded_by ? <Badge tone="sky">{t("superseded")}</Badge> : null}
        </span>
      </div>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
        {p.collected_at ? (
          <>
            <dt className="text-muted">{t("collected")}</dt>
            <dd>{f.date(p.collected_at)}</dd>
          </>
        ) : null}
        {p.evidence_ref ? (
          <>
            <dt className="text-muted">{t("evidence")}</dt>
            <dd className="break-all">{p.evidence_ref}</dd>
          </>
        ) : null}
        {p.description ? (
          <>
            <dt className="text-muted">{t("provenanceNote")}</dt>
            <dd>{p.description}</dd>
          </>
        ) : null}
        <dt className="text-muted">{t("notice")}</dt>
        <dd>{p.notice_given ? t("noticeYes") : t("noticeNo")}</dd>
        {p.fields.length ? (
          <>
            <dt className="text-muted">{t("fields")}</dt>
            <dd className="latin">{f.list(p.fields)}</dd>
          </>
        ) : null}
      </dl>
      {p.batch_id ? (
        <Link
          href={`/imports/${p.batch_id}`}
          className="text-accent mt-2 inline-flex items-center gap-1 text-xs hover:underline"
        >
          {t("viewBatch")}
          <ArrowRight className="size-3 rtl:rotate-180" aria-hidden />
        </Link>
      ) : null}
    </li>
  );
}

function ProvenanceCard({ talent }: { talent: Talent }) {
  const t = useTranslations("talent");
  const [all, setAll] = useState(false);
  const ledger = usePaged<Evidence>(
    ["talent", talent.id, "provenance"],
    async (cursor) =>
      (
        await getJson<Page<Evidence>>(
          `/v1/talent/${talent.id}/provenance${qs({ limit: 50, cursor })}`,
        )
      ).data,
    all,
  );
  const shown = talent.provenance.length;
  const more = talent.provenance_total > shown;
  const items = all && ledger.items.length ? ledger.items : talent.provenance;
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<Route aria-hidden />}>{t("provenance")}</CardTitle>
        <p className="text-muted text-xs">{t("provenanceHelp")}</p>
      </CardHeader>
      <CardContent>
        <ol className="flex flex-col gap-3">
          {items.map((p) => (
            <EvidenceItem key={p.id} p={p} />
          ))}
        </ol>
        {more && !all ? (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-muted text-xs">
              {t("provenanceShowing", { shown, total: talent.provenance_total })}
            </p>
            <Button variant="outline" size="sm" onClick={() => setAll(true)}>
              {t("provenanceShowAll", { total: talent.provenance_total })}
            </Button>
          </div>
        ) : null}
        {all ? (
          <LoadMore
            hasNext={Boolean(ledger.hasNextPage)}
            loading={ledger.isFetchingNextPage}
            onClick={() => ledger.fetchNextPage()}
          />
        ) : null}
      </CardContent>
    </Card>
  );
}

export function TalentDetail({ id }: { id: string }) {
  const t = useTranslations("talent");
  const ts = useTranslations("status");
  const tc = useTranslations("common");
  const locale = useLocale();
  const f = useFormat();
  const { atLeast } = useSession();
  const canWrite = atLeast("recruiter");
  const [dialog, setDialog] = useState<
    null | "pool" | "interaction" | "message" | "edit" | "dnc" | "archive" | "kadr"
  >(null);
  const query = useQuery({
    queryKey: ["talent", id],
    queryFn: () => getJson<Talent>(`/v1/talent/${id}`),
    retry: false,
  });
  const close = () => setDialog(null);
  const statusAction = useAction({
    mutationFn: (action: "do-not-contact" | "archive") =>
      sendJson<Schemas["StatusChangeOut"]>("POST", `/v1/talent/${id}/${action}`),
    invalidate: [["talent"]],
    success: t("statusChanged"),
    onSuccess: close,
  });
  const tag = useAction({
    mutationFn: (tagId: string) =>
      sendJson<Schemas["BulkOut"]>("POST", "/v1/talent/bulk", {
        talent_ids: [id],
        action: "tag",
        tag_id: tagId,
      }),
    invalidate: [["talent", id], ["tags"]],
  });
  const untag = useAction({
    mutationFn: (tagId: string) =>
      sendJson<Schemas["BulkOut"]>("POST", "/v1/talent/bulk", {
        talent_ids: [id],
        action: "untag",
        tag_id: tagId,
      }),
    invalidate: [["talent", id]],
  });
  if (query.isLoading) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="rounded-card h-36" />
        <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
          <Skeleton className="rounded-card h-96" />
          <Skeleton className="rounded-card h-96" />
        </div>
      </div>
    );
  }
  if (query.error instanceof ApiError && query.error.status === 404) {
    return (
      <EmptyState
        art="people"
        title={t("notFound")}
        description={t("notFoundBody")}
        action={
          <Link href="/talent" className={buttonVariants({ variant: "outline" })}>
            {t("backToBank")}
          </Link>
        }
      />
    );
  }
  if (query.isError || !query.data) {
    return (
      <ErrorState
        title={t("loadError")}
        action={
          <Button onClick={() => query.refetch()}>
            <RotateCcw aria-hidden />
            {tc("retry")}
          </Button>
        }
      />
    );
  }
  const { data: talent, etag } = query.data;
  const name =
    (locale === "en" ? talent.name_en : null) || talent.display_name || talent.name_en || "—";
  const secondary = locale === "en" ? talent.name_fa : talent.name_en;
  const canMessage =
    talent.status === "active" &&
    talent.contactability_detail.some(
      (c) => c.state === "allowed" || c.state === "one_to_one_only",
    );
  return (
    <div className="flex flex-col gap-5">
      <Link
        href="/talent"
        className="text-muted hover:text-fg inline-flex w-fit items-center gap-1 text-sm"
      >
        <ArrowRight className="size-4 ltr:rotate-180" aria-hidden />
        {t("backToBank")}
      </Link>
      {talent.merged_into ? (
        <Link
          href={`/talent/${talent.merged_into}`}
          className="rounded-control border-violet/30 bg-violet/10 flex items-center gap-2 border px-3 py-2 text-sm text-violet-700 dark:text-violet-300"
        >
          <GitMerge className="size-4" aria-hidden />
          {t("mergedInto")}
        </Link>
      ) : null}
      <AiInsight
        endpoint="/api/v1/ai"
        product="ahanroba"
        surface="talent"
        task="summarize"
        locale={locale === "fa" ? "fa" : "en"}
        heading={
          locale === "fa" ? "خلاصه‌ی هوش مصنوعی از این پرونده" : "AI summary of this profile"
        }
        instruction="Summarise this talent profile for a recruiter: what the person does, how fresh the record is, and whether and how they may be contacted. Describe the record; never score or rank the person."
        context={{
          headline: talent.headline ?? null,
          summary: (talent.summary ?? "").slice(0, 1500),
          skills: talent.skills.slice(0, 25),
          industries: talent.industries,
          years_of_experience: talent.experience_years ?? null,
          city: talent.city_label ?? talent.city ?? null,
          open_to_remote: talent.remote_ok ?? null,
          record_status: talent.status,
          resume_age: talent.resume_age ?? null,
          record_may_be_stale: Boolean(talent.freshness_warning),
          last_interaction_at: talent.last_interaction_at ?? null,
          works_at_a_company_we_must_not_approach: Boolean(talent.off_limits_company),
          how_we_may_contact: talent.contactability_detail.map((c) => ({
            channel: c.channel,
            state: c.state,
          })),
          in_pools: talent.pools.length,
          tags: talent.tags,
        }}
      />
      <Card className="relative overflow-hidden p-5 sm:p-6">
        <div className="flex flex-col gap-5 md:flex-row md:items-start md:justify-between">
          <div className="flex min-w-0 items-start gap-4">
            <Avatar name={name} size={64} />
            <div className="flex min-w-0 flex-col gap-1.5">
              <h1 className="text-2xl font-bold tracking-tight text-balance">{name}</h1>
              {secondary ? (
                <p
                  className={cn("text-muted text-sm", locale === "fa" && "latin")}
                  dir={locale === "fa" ? "ltr" : "rtl"}
                >
                  {secondary}
                </p>
              ) : null}
              <p className="text-muted flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
                {talent.headline ? (
                  <span className="inline-flex items-center gap-1">
                    <Briefcase className="size-3.5" aria-hidden />
                    {talent.headline}
                  </span>
                ) : null}
                {talent.city_label || talent.city ? (
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="size-3.5" aria-hidden />
                    {talent.city_label ?? talent.city}
                  </span>
                ) : null}
                {talent.remote_ok ? <span className="text-accent">{t("remote")}</span> : null}
                {talent.experience_years != null ? (
                  <span className="num">{t("years", { count: talent.experience_years })}</span>
                ) : null}
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                {talent.status !== "active" ? (
                  <Badge tone={talent.status === "do_not_contact" ? "danger" : "neutral"}>
                    {ts(talent.status)}
                  </Badge>
                ) : null}
                <Freshness age={talent.resume_age} warning={talent.freshness_warning} />
                <SourceBadges sources={talent.sources} />
                {talent.off_limits_company ? (
                  <Badge tone="danger">
                    <ShieldAlert aria-hidden />
                    {t("offLimits", { company: talent.off_limits_company })}
                  </Badge>
                ) : null}
                {talent.tags.map((tagItem) =>
                  canWrite ? (
                    <button
                      key={tagItem.id}
                      type="button"
                      onClick={() => untag.mutate(tagItem.id)}
                      aria-label={t("removeTag", { name: tagItem.name })}
                      className="rounded-full"
                    >
                      <TagBadge tag={tagItem} />
                    </button>
                  ) : (
                    <TagBadge key={tagItem.id} tag={tagItem} />
                  ),
                )}
                {canWrite ? (
                  <TagPicker
                    active={talent.tags.map((x) => x.id)}
                    onPick={(picked) => tag.mutate(picked.id)}
                    trigger={
                      <Button size="sm" variant="ghost" className="h-6 px-2 text-xs">
                        <Tag aria-hidden />
                        {t("addTag")}
                      </Button>
                    }
                  />
                ) : null}
              </div>
            </div>
          </div>
          {canWrite ? (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="primary" onClick={() => setDialog("pool")}>
                <UsersRound aria-hidden />
                {t("addToPool")}
              </Button>
              <Button variant="outline" onClick={() => setDialog("interaction")}>
                <PhoneCall aria-hidden />
                {t("logInteraction")}
              </Button>
              {canMessage ? (
                <Button variant="outline" onClick={() => setDialog("message")}>
                  <MessageSquareText aria-hidden />
                  {t("sendMessage")}
                </Button>
              ) : null}
              <Menu>
                <MenuTrigger asChild>
                  <Button variant="ghost" size="icon" aria-label={tc("actions")}>
                    <MoreHorizontal aria-hidden />
                  </Button>
                </MenuTrigger>
                <MenuContent>
                  <MenuItem onSelect={() => setDialog("edit")}>
                    <Pencil aria-hidden />
                    {t("editProfile")}
                  </MenuItem>
                  <MenuItem onSelect={() => setDialog("kadr")}>
                    <Send aria-hidden />
                    {t("sendToKadr")}
                  </MenuItem>
                  <MenuSeparator />
                  {talent.status !== "archived" ? (
                    <MenuItem onSelect={() => setDialog("archive")}>
                      <Archive aria-hidden />
                      {t("archive")}
                    </MenuItem>
                  ) : null}
                  {talent.status !== "do_not_contact" ? (
                    <MenuItem onSelect={() => setDialog("dnc")} className="text-danger">
                      <Ban aria-hidden />
                      {t("doNotContact")}
                    </MenuItem>
                  ) : null}
                </MenuContent>
              </Menu>
            </div>
          ) : null}
        </div>
        <p className="text-muted mt-4 text-xs">
          {talent.last_interaction_at
            ? t("lastInteraction", { when: f.ago(talent.last_interaction_at) })
            : t("noInteraction")}
        </p>
      </Card>
      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Card className="p-0">
          <Tabs defaultValue="profile" dir={locale === "fa" ? "rtl" : "ltr"}>
            <div className="border-line border-b px-4 pt-3">
              <TabsList>
                <TabsTrigger value="profile">
                  <UserRound
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("profile")}
                </TabsTrigger>
                <TabsTrigger value="timeline">
                  <History
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("timeline")}
                </TabsTrigger>
                <TabsTrigger value="notes">
                  <NotebookPen
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("notes")}
                </TabsTrigger>
                <TabsTrigger value="resume">
                  <FileText
                    aria-hidden
                    className="me-2 inline-block size-4 shrink-0 align-[-0.15em]"
                  />
                  {t("resume")}
                </TabsTrigger>
              </TabsList>
            </div>
            <div className="p-5">
              <TabsContent value="profile">
                <ProfilePanel talent={talent} />
              </TabsContent>
              <TabsContent value="timeline">
                <TimelinePanel id={id} />
              </TabsContent>
              <TabsContent value="notes">
                <NotesPanel id={id} canWrite={canWrite} />
              </TabsContent>
              <TabsContent value="resume">
                <ResumePanel id={id} hasFile={talent.has_resume_file} />
              </TabsContent>
            </div>
          </Tabs>
        </Card>
        <aside className="flex flex-col gap-4">
          <ContactabilityCard talent={talent} />
          {atLeast("recruiter") ? <ContactsCard id={id} points={talent.contact_points} /> : null}
          {talent.kadr ? <KadrCard talentId={id} kadr={talent.kadr} canCheck={canWrite} /> : null}
          {talent.pools.length ? (
            <Card>
              <CardHeader>
                <CardTitle icon={<Layers aria-hidden />}>{t("pools")}</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="flex flex-col gap-1">
                  {talent.pools.map((p) => (
                    <li key={p.id}>
                      <Link
                        href={`/pools/${p.id}`}
                        className="rounded-control hover:bg-accent-soft flex items-center gap-2 px-2 py-1.5 text-sm"
                      >
                        <UsersRound className="text-accent size-4" aria-hidden />
                        {p.name}
                      </Link>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}
          <ProvenanceCard talent={talent} />
        </aside>
      </div>
      {dialog === "pool" ? <AddToPoolDialog refs={[id]} open onOpenChange={close} /> : null}
      {dialog === "kadr" ? <KadrDialog talentId={id} open onOpenChange={close} /> : null}
      {dialog === "interaction" ? <InteractionDialog id={id} open onOpenChange={close} /> : null}
      {dialog === "message" ? (
        <MessageDialog id={id} talent={talent} open onOpenChange={close} />
      ) : null}
      {dialog === "edit" ? (
        <EditTalentDialog talent={talent} etag={etag} open onOpenChange={close} />
      ) : null}
      <Confirm
        open={dialog === "dnc"}
        onOpenChange={close}
        title={t("doNotContact")}
        description={t("doNotContactConfirm")}
        confirmLabel={t("doNotContact")}
        danger
        pending={statusAction.isPending}
        onConfirm={() => statusAction.mutate("do-not-contact")}
      />
      <Confirm
        open={dialog === "archive"}
        onOpenChange={close}
        title={t("archive")}
        description={t("archiveConfirm")}
        confirmLabel={t("archive")}
        pending={statusAction.isPending}
        onConfirm={() => statusAction.mutate("archive")}
      />
    </div>
  );
}
