"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Input } from "@resana/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@resana/ui/popover";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@resana/ui/select";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { Checkbox } from "@resana/ui/toggles";
import { FolderInput, Plus, RotateCcw, Search, SlidersHorizontal, X } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { LoadMore } from "@/components/data/load-more";
import { PageHeader } from "@/components/page-header";
import { useSession } from "@/components/shell/session-context";
import { ContactStrip, Freshness, SourceBadges } from "@/components/talent/badges";
import { PersonCell } from "@/components/talent/person-cell";
import { Link, useRouter } from "@/i18n/navigation";
import { getJson, qs, type Schemas } from "@/lib/api/client";
import { useDebounced } from "@/lib/debounce";
import { useFormat } from "@/lib/format";
import { useHotkeys } from "@/lib/hotkeys";
import { type Page, usePaged } from "@/lib/paged";

import { BulkBar } from "./bulk-bar";
import { DuplicateReview } from "./duplicate-review";
import { NewTalentDialog } from "./new-talent";
import { useTags } from "./tags";

type Talent = Schemas["TalentSummary"];

const ALL = "__all";
const STATUSES = ["active", "archived", "do_not_contact"] as const;
const CONTACT = ["allowed", "one_to_one_only", "re_permission_only", "blocked"] as const;
const ACTIVITY = ["quiet", "active"] as const;
const SOURCES = [
  "cv_upload",
  "spreadsheet",
  "ats_export",
  "kadr",
  "manual",
  "referral",
  "resana_network",
] as const;

function FilterSelect({
  id,
  label,
  value,
  onChange,
  options,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const tc = useTranslations("common");
  return (
    <div className="flex flex-col gap-1.5">
      <span id={`filter-${id}`} className="text-muted text-xs font-medium">
        {label}
      </span>
      <Select value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)}>
        <SelectTrigger aria-labelledby={`filter-${id}`} className="h-11 w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={ALL}>{tc("all")}</SelectItem>
          {options.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

export function TalentPage() {
  const t = useTranslations("talent");
  const ts = useTranslations("status");
  const tcon = useTranslations("contact");
  const tsrc = useTranslations("source");
  const tc = useTranslations("common");
  const f = useFormat();
  const router = useRouter();
  const { atLeast } = useSession();
  const canWrite = atLeast("recruiter");
  const tags = useTags();
  const address = useSearchParams();
  const known = (key: string, values: readonly string[]) => {
    const value = address.get(key) ?? "";
    return values.includes(value) ? value : "";
  };
  const [q, setQ] = useState((address.get("q") ?? "").slice(0, 200));
  const [status, setStatus] = useState(known("status", STATUSES));
  const [contactable, setContactable] = useState(known("contactable", CONTACT));
  const [source, setSource] = useState(known("source", SOURCES));
  const [tagId, setTagId] = useState(address.get("tag_id") ?? "");
  const [activity, setActivity] = useState(known("activity", ACTIVITY));
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [cursor, setCursor] = useState(0);
  const [creating, setCreating] = useState(false);
  const query = useDebounced(q.trim(), 300);
  const filters = { q: query, status, contactable, source, tag_id: tagId, activity };
  const wanted = qs(filters);
  // the filters live in the address, so a reload or a shared link shows the same list
  useEffect(() => {
    window.history.replaceState(null, "", `${window.location.pathname}${wanted}`);
  }, [wanted]);
  const list = usePaged<Talent>(["talent", filters], async (next) => {
    const { data } = await getJson<Page<Talent>>(
      `/v1/talent${qs({ ...filters, limit: 30, cursor: next })}`,
    );
    return data;
  });
  const selectionKey = qs({ ...filters, q: q.trim() });
  const [scope, setScope] = useState(selectionKey);
  if (scope !== selectionKey) {
    setScope(selectionKey);
    if (selected.size) setSelected(new Set());
    setCursor(0);
  }
  const pending = query !== q.trim();
  const items = list.items;
  const checked = items.filter((person) => selected.has(person.id)).map((person) => person.id);
  const queryLabel = canWrite ? t("filterQuery") : t("filterSharedQuery");
  const filtered = Boolean(query || status || contactable || source || tagId || activity);
  const active = [
    status && {
      key: "status",
      label: t("filterStatus"),
      value: ts(status),
      clear: () => setStatus(""),
    },
    contactable && {
      key: "contact",
      label: t("filterContact"),
      value: tcon(`state.${contactable}`),
      clear: () => setContactable(""),
    },
    source && {
      key: "source",
      label: t("filterSource"),
      value: tsrc(source),
      clear: () => setSource(""),
    },
    activity && {
      key: "activity",
      label: t("filterActivity"),
      value: t(`activity.${activity}`),
      clear: () => setActivity(""),
    },
    tagId && {
      key: "tag",
      label: t("tags"),
      value: tags.data?.find((tag) => tag.id === tagId)?.name ?? tagId,
      clear: () => setTagId(""),
    },
  ].filter((a): a is { key: string; label: string; value: string; clear: () => void } =>
    Boolean(a),
  );
  const clearFilters = () => {
    setQ("");
    setStatus("");
    setContactable("");
    setSource("");
    setTagId("");
    setActivity("");
  };
  const toggle = (id: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const allSelected = items.length > 0 && items.every((i) => selected.has(i.id));
  const bindings = useMemo(
    () => ({
      j: () => setCursor((c) => Math.min(c + 1, Math.max(items.length - 1, 0))),
      k: () => setCursor((c) => Math.max(c - 1, 0)),
      x: () => {
        const item = items[cursor];
        if (canWrite && item) toggle(item.id);
      },
      enter: () => {
        const item = items[cursor];
        if (item) router.push(`/talent/${item.id}`);
      },
    }),
    [items, cursor, router, canWrite],
  );
  useHotkeys(bindings, items.length > 0 && !creating && !pending && !list.isError);
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          canWrite ? (
            <>
              <DuplicateReview />
              <Link href="/imports/new" className={buttonVariants({ variant: "outline" })}>
                <FolderInput aria-hidden />
                {t("import")}
              </Link>
              <Button variant="primary" onClick={() => setCreating(true)}>
                <Plus aria-hidden />
                {t("new")}
              </Button>
            </>
          ) : null
        }
      />
      <div className="mb-4 flex flex-col gap-3">
        <div className="flex items-center gap-2">
          <div className="relative min-w-0 flex-1">
            <Search
              className="text-muted pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2"
              aria-hidden
            />
            <label htmlFor="talent-q" className="sr-only">
              {queryLabel}
            </label>
            <Input
              id="talent-q"
              type="search"
              maxLength={200}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={queryLabel}
              className="h-11 ps-9"
            />
          </div>
          <Popover>
            <PopoverTrigger asChild>
              <Button
                variant="outline"
                className="h-11 shrink-0 max-sm:relative max-sm:w-11 max-sm:px-0"
              >
                <SlidersHorizontal aria-hidden />
                <span className="max-sm:sr-only">{tc("filters")}</span>
                {active.length ? (
                  <span className="bg-flow rtl:bg-flow-rtl num min-w-5 rounded-full px-1.5 text-xs leading-5 text-white max-sm:absolute max-sm:-end-1 max-sm:-top-1">
                    {f.n(active.length)}
                  </span>
                ) : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent
              align="end"
              className="flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-3"
            >
              <FilterSelect
                id="status"
                label={t("filterStatus")}
                value={status}
                onChange={setStatus}
                options={STATUSES.map((s) => ({ value: s, label: ts(s) }))}
              />
              <FilterSelect
                id="contact"
                label={t("filterContact")}
                value={contactable}
                onChange={setContactable}
                options={CONTACT.map((s) => ({ value: s, label: tcon(`state.${s}`) }))}
              />
              <FilterSelect
                id="source"
                label={t("filterSource")}
                value={source}
                onChange={setSource}
                options={SOURCES.map((s) => ({ value: s, label: tsrc(s) }))}
              />
              <FilterSelect
                id="activity"
                label={t("filterActivity")}
                value={activity}
                onChange={setActivity}
                options={ACTIVITY.map((a) => ({ value: a, label: t(`activity.${a}`) }))}
              />
              {tags.data?.length ? (
                <FilterSelect
                  id="tag"
                  label={t("tags")}
                  value={tagId}
                  onChange={setTagId}
                  options={tags.data.map((tag) => ({ value: tag.id, label: tag.name }))}
                />
              ) : null}
              {active.length ? (
                <Button
                  variant="ghost"
                  size="sm"
                  className="min-h-11 self-start"
                  onClick={clearFilters}
                >
                  <X aria-hidden />
                  {t("clearFilters")}
                </Button>
              ) : null}
            </PopoverContent>
          </Popover>
        </div>
        {list.total !== null ? (
          <p role="status" className="text-muted text-sm tabular-nums">
            {t("found", { count: list.total })}
          </p>
        ) : null}
        {active.length || query ? (
          <div className="flex flex-wrap items-center gap-2">
            {active.map((a) => (
              <button
                key={a.key}
                type="button"
                onClick={a.clear}
                aria-label={t("removeFilter", { name: `${a.label}: ${a.value}` })}
                className="border-line bg-surface hover:border-ink-400/50 inline-flex min-h-11 items-center gap-1.5 rounded-full border ps-3 pe-2 text-xs transition"
              >
                <span className="text-muted">{a.label}:</span>
                <span className="font-medium">{a.value}</span>
                <X className="text-muted size-3.5" aria-hidden />
              </button>
            ))}
            <Button variant="link" size="sm" className="min-h-11" onClick={clearFilters}>
              <X aria-hidden />
              {t("clearFilters")}
            </Button>
          </div>
        ) : null}
      </div>
      {list.isError ? (
        <ErrorState
          title={t("loadError")}
          action={
            <Button onClick={() => list.refetch()}>
              <RotateCcw aria-hidden />
              {tc("retry")}
            </Button>
          }
        />
      ) : null}
      {list.isLoading ? (
        <div className="flex flex-col gap-2">
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="rounded-control h-16" />
          ))}
        </div>
      ) : null}
      {!list.isLoading && !list.isError && items.length === 0 ? (
        <EmptyState
          art="people"
          title={filtered ? t("noMatches") : t("empty")}
          description={filtered ? t("noMatchesBody") : t("emptyBody")}
          action={
            !filtered && canWrite ? (
              <Link href="/imports/new" className={buttonVariants({ variant: "primary" })}>
                <FolderInput aria-hidden />
                {t("import")}
              </Link>
            ) : null
          }
        />
      ) : null}
      {items.length ? (
        <>
          <Card className="hidden overflow-hidden p-0 md:block">
            <Table>
              <THead>
                <tr>
                  {canWrite ? (
                    <Th className="w-10">
                      <Checkbox
                        disabled={pending}
                        aria-label={t("selectAll")}
                        checked={allSelected}
                        onCheckedChange={(v) =>
                          setSelected(v ? new Set(items.map((i) => i.id)) : new Set())
                        }
                      />
                    </Th>
                  ) : null}
                  <Th>{t("columns.person")}</Th>
                  <Th>{t("columns.experience")}</Th>
                  <Th>{t("columns.contact")}</Th>
                  <Th>{t("columns.source")}</Th>
                  <Th>{t("columns.lastInteraction")}</Th>
                </tr>
              </THead>
              <tbody>
                {items.map((item, i) => (
                  <Tr
                    key={item.id}
                    aria-selected={selected.has(item.id)}
                    className={cn(
                      i === cursor && "bg-accent-soft/60",
                      selected.has(item.id) && "bg-sky/5",
                    )}
                    onMouseEnter={() => setCursor(i)}
                  >
                    {canWrite ? (
                      <Td>
                        <Checkbox
                          disabled={pending}
                          aria-label={t("selectOne", { name: item.display_name ?? item.id })}
                          checked={selected.has(item.id)}
                          onCheckedChange={() => toggle(item.id)}
                        />
                      </Td>
                    ) : null}
                    <Td className="max-w-80">
                      <PersonCell person={item} />
                      {item.tags.length ? (
                        <span className="mt-1 flex flex-wrap gap-1 ps-12">
                          {item.tags.map((tag) => (
                            <Badge key={tag.id} tone="sky">
                              {tag.name}
                            </Badge>
                          ))}
                        </span>
                      ) : null}
                    </Td>
                    <Td className="whitespace-nowrap">
                      <span className="num">
                        {item.experience_years != null
                          ? t("years", { count: item.experience_years })
                          : "—"}
                      </span>
                      {item.resume_age ? (
                        <span className="mt-1 block">
                          <Freshness age={item.resume_age} warning={item.freshness_warning} />
                        </span>
                      ) : null}
                    </Td>
                    <Td>
                      <ContactStrip
                        states={item.contactability}
                        reasons={item.contactability_reasons}
                        compact
                      />
                    </Td>
                    <Td>
                      <SourceBadges sources={item.sources} />
                    </Td>
                    <Td className="text-muted text-xs whitespace-nowrap">
                      {item.last_interaction_at
                        ? f.ago(item.last_interaction_at)
                        : t("noInteraction")}
                    </Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </Card>
          <ul className="flex flex-col gap-2 md:hidden">
            {items.map((item) => (
              <li key={item.id}>
                <Card className="flex flex-col gap-3 p-4">
                  <div className="flex items-start gap-3">
                    {canWrite ? (
                      <Checkbox
                        className="relative mx-3 mt-3 after:absolute after:size-11 after:content-['']"
                        disabled={pending}
                        aria-label={t("selectOne", { name: item.display_name ?? item.id })}
                        checked={selected.has(item.id)}
                        onCheckedChange={() => toggle(item.id)}
                      />
                    ) : null}
                    <PersonCell person={item} />
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <ContactStrip
                      states={item.contactability}
                      reasons={item.contactability_reasons}
                      compact
                    />
                    <Freshness age={item.resume_age} warning={item.freshness_warning} />
                    <SourceBadges sources={item.sources} />
                  </div>
                </Card>
              </li>
            ))}
          </ul>
          <LoadMore
            hasNext={Boolean(list.hasNextPage)}
            loading={list.isFetchingNextPage}
            onClick={() => list.fetchNextPage()}
          />
          <p className="text-muted hidden text-center text-xs md:block">{t("keyboardHint")}</p>
        </>
      ) : null}
      {canWrite && !list.isError && !pending && checked.length ? (
        <BulkBar key={selectionKey} ids={checked} onClear={() => setSelected(new Set())} />
      ) : null}
      {creating ? <NewTalentDialog open={creating} onOpenChange={setCreating} /> : null}
    </>
  );
}
