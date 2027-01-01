"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState, Kbd, Skeleton } from "@resana/ui/feedback";
import { Segmented, SegmentedItem } from "@resana/ui/segmented";
import { Checkbox } from "@resana/ui/toggles";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Globe2,
  Plus,
  Search,
  ShieldAlert,
  Sparkles,
  Tag,
  UsersRound,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { type FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useSession } from "@/components/shell/session-context";
import { AddToPoolDialog } from "@/components/talent/add-to-pool";
import { ContactStrip, Freshness, SourceBadges } from "@/components/talent/badges";
import { PersonCell } from "@/components/talent/person-cell";
import { TagPicker } from "@/features/talent/tags";
import { usePathname, useRouter } from "@/i18n/navigation";
import { ApiError, getJson, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useHotkeys } from "@/lib/hotkeys";
import { useAction, useProblemToast } from "@/lib/use-api";

import { NetworkCard } from "./network-card";
import { SavedSearches, SaveSearchDialog, useSavedSearches } from "./saved-searches";

type Result = Schemas["SearchOut"];
type Own = Schemas["OwnResult"];
type Net = Schemas["NetworkResult"];
type Filters = Record<string, unknown>;
type Scope = "own" | "network";

const LIST_KEYS = ["roles", "skills", "locations", "industries", "sources"] as const;
const FACET_TARGET: Record<string, string> = {
  skills: "skills",
  city: "locations",
  sources: "sources",
};

function chipsOf(
  filters: Filters,
  name: (key: string, value: unknown) => string,
): { key: string; value: unknown; label: string }[] {
  const out: { key: string; value: unknown; label: string }[] = [];
  for (const key of LIST_KEYS) {
    const list = filters[key];
    if (Array.isArray(list)) list.forEach((v) => out.push({ key, value: v, label: name(key, v) }));
  }
  for (const key of [
    "seniority",
    "min_years",
    "remote_ok",
    "contactable_only",
    "fresh_within_months",
  ]) {
    const value = filters[key];
    if (value !== null && value !== undefined && value !== false && value !== "")
      out.push({ key, value, label: name(key, value) });
  }
  return out;
}

function without(filters: Filters, key: string, value: unknown): Filters {
  const next = { ...filters };
  const list = next[key];
  if (Array.isArray(list)) next[key] = list.filter((v) => v !== value);
  else delete next[key];
  return next;
}

export function SearchPage() {
  const params = useSearchParams();
  const query = params.get("q") ?? "";
  const savedId = query ? null : params.get("saved");
  const savedList = useSavedSearches();
  const saved = savedList.data?.find((s) => s.id === savedId);
  if (savedId && savedList.isPending) return <Skeleton className="rounded-card h-24" />;
  return (
    <SearchResults
      key={savedId ? `saved:${savedId}:${saved?.id ?? ""}` : `query:${query}`}
      query={saved?.query_text ?? query}
      saved={saved}
      missing={!!savedId && !saved}
      savedList={savedList.data}
    />
  );
}

function SearchResults({
  query,
  saved,
  missing,
  savedList,
}: {
  query: string;
  saved: Schemas["SavedSearchOut"] | undefined;
  missing: boolean;
  savedList: Schemas["SavedSearchOut"][] | undefined;
}) {
  const t = useTranslations("search");
  const tsens = useTranslations("sensitive");
  const tsrc = useTranslations("source");
  const f = useFormat();
  const router = useRouter();
  const pathname = usePathname();
  const client = useQueryClient();
  const onProblem = useProblemToast();
  const { atLeast } = useSession();
  const [draft, setDraft] = useState(query);
  const [result, setResult] = useState<Result | null>(null);
  const [own, setOwn] = useState<Own[]>([]);
  const [network, setNetwork] = useState<Net[]>([]);
  const [filters, setFilters] = useState<Filters | null>(null);
  const [scope, setScope] = useState<Scope>("own");
  const [rejected, setRejected] = useState<string[] | null>(null);
  const [cursor, setCursor] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [poolRefs, setPoolRefs] = useState<string[] | null>(null);
  const [saving, setSaving] = useState(false);
  const [tagFor, setTagFor] = useState<string | null>(null);
  const itemRefs = useRef<(HTMLLIElement | null)[]>([]);
  const started = useRef(false);
  const generation = useRef(0);
  const requested = saved?.scope ?? "both";
  const searchScope =
    atLeast("recruiter") && (requested === "network" || requested === "both") ? requested : "own";
  const run = useAction({
    mutationFn: (input: { filters: Filters | null; generation: number }) =>
      sendJson<Result>("POST", "/v1/search", {
        query,
        scope: searchScope,
        filters: input.filters ?? undefined,
        use_parsed: input.filters === null,
        limit: 20,
      }),
    onMutate: (input) => {
      setRejected(null);
      setResult(null);
      setFilters(input.filters);
      setOwn([]);
      setNetwork([]);
      setSelected(new Set());
    },
    onSuccess: (out, input) => {
      if (input.generation !== generation.current) return;
      setResult(out);
      if (!out.own && out.network) setScope("network");
      else if (!out.network) setScope("own");
      setOwn(out.own?.items ?? []);
      setNetwork(out.network?.items ?? []);
      setFilters(out.parsed_filters);
      setCursor(0);
    },
    onError: (error, input) => {
      if (input.generation !== generation.current) return;
      if (error instanceof ApiError && error.slug === "sensitive-filter-rejected") {
        const list = error.problem.rejected;
        setRejected(Array.isArray(list) ? list.map(String) : []);
        setResult(null);
      }
    },
  });
  const more = useAction({
    mutationFn: async (page: { id: string; cursor: string; generation: number }) =>
      (await getJson<Result>(`/v1/search/${page.id}?cursor=${encodeURIComponent(page.cursor)}`))
        .data,
    onSuccess: (out, page) => {
      if (page.generation !== generation.current || out.search_id !== page.id) return;
      setResult((r) => (r ? { ...r, next_cursor: out.next_cursor } : null));
      setOwn((items) => [...items, ...(out.own?.items ?? [])]);
      setNetwork((items) => [...items, ...(out.network?.items ?? [])]);
    },
  });
  const { mutate } = run;
  const execute = useCallback(
    (filters: Filters | null) => {
      mutate({ filters, generation: ++generation.current });
    },
    [mutate],
  );
  const initialFilters = saved && Object.keys(saved.filters).length ? saved.filters : null;
  useEffect(() => {
    if (started.current || (!query && !saved)) return;
    started.current = true;
    execute(initialFilters);
  }, [query, saved, initialFilters, execute]);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = draft.trim();
    if (!q) return;
    if (!saved && q === query) execute(null);
    else router.replace(`${pathname}?q=${encodeURIComponent(q)}`);
  };
  const refine = (next: Filters) => {
    execute(next);
  };
  const facetPick = (facet: string, key: string) => {
    const base = { ...(filters ?? {}) };
    if (facet === "contactable") base.contactable_only = key === "yes";
    else if (facet === "experience") base.min_years = Number.parseInt(key, 10) || 0;
    else {
      const target = FACET_TARGET[facet];
      if (!target) return;
      const list = Array.isArray(base[target]) ? (base[target] as unknown[]) : [];
      if (!list.includes(key)) base[target] = [...list, key];
    }
    refine(base);
  };
  const toggle = (id: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const bindings = useMemo(() => {
    const move = (delta: number) =>
      setCursor((c) => {
        const next = Math.max(0, Math.min(c + delta, own.length - 1));
        itemRefs.current[next]?.scrollIntoView({ block: "nearest" });
        itemRefs.current[next]
          ?.querySelector<HTMLAnchorElement>("a")
          ?.focus({ preventScroll: true });
        return next;
      });
    return {
      j: () => move(1),
      k: () => move(-1),
      x: () => {
        const item = own[cursor];
        if (item) toggle(item.id);
      },
      p: () => {
        const ids = selected.size ? [...selected] : own[cursor] ? [own[cursor].id] : [];
        if (ids.length) setPoolRefs(ids);
      },
      t: () => {
        const item = own[cursor];
        if (item) setTagFor(item.id);
      },
    };
  }, [own, cursor, selected]);
  useHotkeys(bindings, scope === "own" && own.length > 0 && !poolRefs && !saving && !tagFor);
  const tag = useAction({
    mutationFn: (input: { ids: string[]; tagId: string }) =>
      sendJson<Schemas["BulkOut"]>("POST", "/v1/talent/bulk", {
        talent_ids: input.ids,
        action: "tag",
        tag_id: input.tagId,
      }),
    success: t("tagged"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["talent"] }),
    onError: onProblem,
  });
  const labels = result?.filter_labels ?? {};
  const chips = chipsOf(filters ?? {}, (key, value) => {
    const raw = String(value);
    if (key === "sources") return tsrc.has(raw) ? tsrc(raw) : raw;
    if (typeof value === "number") return f.n(value);
    return labels[key]?.[raw] ?? raw;
  });
  const facets = result?.own?.facets ?? {};
  const ownTotal = result?.own?.total ?? 0;
  const networkTotal = result?.network?.total ?? 0;
  const networkAvailable = result?.network?.available ?? true;
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">{t("title")}</h1>
            <p className="text-muted mt-1 max-w-2xl text-sm">{t("description")}</p>
          </div>
          <SavedSearches
            entries={savedList}
            onRun={(entry) => {
              if (entry.id === saved?.id) {
                setDraft(entry.query_text);
                execute(initialFilters);
              } else router.replace(`${pathname}?saved=${encodeURIComponent(entry.id)}`);
            }}
          />
        </div>
        <form
          onSubmit={submit}
          className="rounded-card border-line bg-surface shadow-glow focus-within:border-accent flex items-center gap-2 border p-2"
          role="search"
        >
          <Sparkles className="text-violet ms-2 size-5 shrink-0" aria-hidden />
          <label htmlFor="nl-query" className="sr-only">
            {t("label")}
          </label>
          <input
            id="nl-query"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={t("placeholder")}
            maxLength={500}
            className="placeholder:text-muted h-11 w-full bg-transparent text-base outline-none"
          />
          <Button
            type="submit"
            variant="primary"
            aria-label={t("submit")}
            disabled={!draft.trim() || run.isPending}
          >
            <Search aria-hidden />
            <span className="hidden sm:inline">{t("submit")}</span>
          </Button>
        </form>
        {missing ? <p role="alert">{t("saved.unavailable")}</p> : null}
        {chips.length || result ? (
          <div className="flex flex-wrap items-center gap-1.5" aria-label={t("understood")}>
            <span className="text-muted text-xs font-medium">{t("understood")}</span>
            {chips.length === 0 ? (
              <span className="text-muted text-xs">{t("noFilters")}</span>
            ) : null}
            {chips.map((chip) => (
              <span
                key={`${chip.key}-${String(chip.value)}`}
                className="border-sky/30 bg-sky/10 dark:text-sky inline-flex items-center gap-1 rounded-full border py-0.5 ps-2.5 pe-1 text-xs font-medium text-sky-700"
              >
                <span className="text-muted">{t(`filterKeys.${chip.key}`)}:</span>
                {chip.key === "remote_ok" || chip.key === "contactable_only"
                  ? t("yes")
                  : chip.label}
                <button
                  type="button"
                  disabled={run.isPending}
                  onClick={() => refine(without(filters ?? {}, chip.key, chip.value))}
                  className="hover:bg-sky/20 rounded-full p-0.5"
                  aria-label={t("removeFilter", { name: chip.label })}
                >
                  <X className="size-3" aria-hidden />
                </button>
              </span>
            ))}
            {result?.semantic_text && !result.degraded ? (
              <span className="text-muted ms-2 truncate text-xs">
                {t("semantic", { text: result.semantic_text })}
              </span>
            ) : null}
          </div>
        ) : null}
        {result?.degraded ? (
          <p className="rounded-control border-copper/30 bg-copper/10 text-copper-700 dark:text-copper flex items-center gap-2 border px-3 py-2 text-xs">
            <AlertTriangle className="size-4" aria-hidden />
            {t("degraded")}
          </p>
        ) : null}
      </div>
      {rejected ? (
        <div
          role="alert"
          className="rounded-card border-red-copper/30 bg-red-copper/10 flex items-start gap-3 border p-4 text-sm"
        >
          <ShieldAlert className="text-danger mt-0.5 size-5 shrink-0" aria-hidden />
          <div className="flex flex-col gap-1">
            <p className="font-bold">{t("rejectedTitle")}</p>
            <p className="text-muted">{t("rejectedBody")}</p>
            {rejected.length ? (
              <p className="flex flex-wrap gap-1">
                {rejected.map((r) => (
                  <Badge key={r} tone="danger">
                    {tsens.has(r) ? tsens(r) : r}
                  </Badge>
                ))}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
      {!result && !run.isPending && !rejected ? (
        <EmptyState art="search" title={t("startTitle")} description={t("startBody")} />
      ) : null}
      {run.isPending ? (
        <div className="flex flex-col gap-2" aria-busy>
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="rounded-card h-24" />
          ))}
        </div>
      ) : null}
      {result && !run.isPending ? (
        <div className="grid items-start gap-5 lg:grid-cols-[14rem_minmax(0,1fr)]">
          <aside
            className="order-2 flex flex-col gap-4 lg:sticky lg:top-20 lg:order-1"
            aria-label={t("facets")}
          >
            {Object.entries(facets).map(([name, values]) => (
              <section key={name} className="flex flex-col gap-1.5">
                <h2 className="text-muted text-xs font-bold">{t(`facetNames.${name}`)}</h2>
                <ul className="flex flex-col">
                  {values.map((v) => (
                    <li key={v.key}>
                      <button
                        type="button"
                        onClick={() => facetPick(name, v.key)}
                        className="rounded-control hover:bg-accent-soft flex w-full items-center justify-between gap-2 px-2 py-1 text-start text-sm"
                      >
                        <span className="truncate">{v.label}</span>
                        <span className="num text-muted text-xs">{f.n(v.count)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </aside>
          <div className="order-1 flex flex-col gap-3 lg:order-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Segmented
                aria-label={t("title")}
                value={scope}
                onValueChange={(v) => setScope(v as Scope)}
              >
                {result.own ? (
                  <SegmentedItem value="own">
                    <UsersRound className="size-4" aria-hidden />
                    {t("ownTab", { count: ownTotal })}
                  </SegmentedItem>
                ) : null}
                {result.network ? (
                  <SegmentedItem value="network">
                    <Globe2 className="size-4" aria-hidden />
                    {t("networkTab", { count: networkTotal })}
                  </SegmentedItem>
                ) : null}
              </Segmented>
              <div className="flex items-center gap-2">
                {selected.size ? (
                  <Button size="sm" variant="soft" onClick={() => setPoolRefs([...selected])}>
                    <UsersRound aria-hidden />
                    {t("addSelected", { count: selected.size })}
                  </Button>
                ) : null}
                <Button size="sm" variant="outline" onClick={() => setSaving(true)}>
                  <Plus aria-hidden />
                  {t("save")}
                </Button>
              </div>
            </div>
            {scope === "own" ? (
              own.length === 0 ? (
                <EmptyState art="search" title={t("noOwn")} description={t("noOwnBody")} />
              ) : (
                <ul className="flex flex-col gap-2">
                  {own.map((item, i) => (
                    <li
                      key={item.id}
                      ref={(el) => {
                        itemRefs.current[i] = el;
                      }}
                      onMouseEnter={() => setCursor(i)}
                    >
                      <Card
                        className={cn(
                          "flex gap-3 p-4 transition",
                          i === cursor && "ring-accent/40 ring-2",
                          selected.has(item.id) && "bg-sky/5",
                        )}
                      >
                        <Checkbox
                          className="mt-3"
                          checked={selected.has(item.id)}
                          onCheckedChange={() => toggle(item.id)}
                          aria-label={t("select", { name: item.display_name ?? item.id })}
                        />
                        <div className="flex min-w-0 flex-1 flex-col gap-2">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <PersonCell person={item} />
                            <div className="flex items-center gap-1.5">
                              <ContactStrip
                                states={item.contactability}
                                reasons={item.contactability_reasons}
                                compact
                              />
                              <Freshness age={item.resume_age} warning={item.freshness_warning} />
                            </div>
                          </div>
                          {item.reasons.length ? (
                            <ul className="flex flex-wrap gap-1.5" aria-label={t("why")}>
                              {item.reasons.map((r, ri) => (
                                <li
                                  key={`${r.text}-${ri}`}
                                  className="bg-violet/10 rounded-full px-2.5 py-0.5 text-xs text-violet-700 dark:text-violet-300"
                                >
                                  {r.text}
                                </li>
                              ))}
                            </ul>
                          ) : null}
                          <div className="flex flex-wrap items-center gap-1.5">
                            <SourceBadges sources={item.sources} />
                            {item.off_limits_company ? (
                              <Badge tone="danger">
                                <ShieldAlert aria-hidden />
                                {t("offLimits", { company: item.off_limits_company })}
                              </Badge>
                            ) : null}
                            {item.skills.slice(0, 6).map((s) => (
                              <span key={s} className="latin text-muted text-xs">
                                #{s}
                              </span>
                            ))}
                            <span className="ms-auto flex gap-1">
                              <Button
                                size="icon-sm"
                                variant="ghost"
                                onClick={() => setPoolRefs([item.id])}
                                aria-label={t("addOne", { name: item.display_name ?? "" })}
                              >
                                <UsersRound aria-hidden />
                              </Button>
                              <TagPicker
                                open={tagFor === item.id}
                                onOpenChange={(open) => setTagFor(open ? item.id : null)}
                                trigger={
                                  <Button
                                    size="icon-sm"
                                    variant="ghost"
                                    aria-label={t("tagOne", { name: item.display_name ?? "" })}
                                  >
                                    <Tag aria-hidden />
                                  </Button>
                                }
                                onPick={(picked) =>
                                  tag.mutate({
                                    ids: selected.has(item.id) ? [...selected] : [item.id],
                                    tagId: picked.id,
                                  })
                                }
                              />
                            </span>
                          </div>
                        </div>
                      </Card>
                    </li>
                  ))}
                </ul>
              )
            ) : !networkAvailable ? (
              <EmptyState
                art="search"
                title={t("networkUnavailable")}
                description={t("networkUnavailableBody")}
              />
            ) : network.length === 0 ? (
              <EmptyState art="search" title={t("noNetwork")} description={t("noNetworkBody")} />
            ) : (
              <>
                <p className="rounded-control bg-accent-soft text-accent px-3 py-2 text-xs">
                  {t("networkHint")}
                </p>
                <ul className="grid gap-3 xl:grid-cols-2">
                  {network.map((item) => (
                    <li key={item.network_ref}>
                      <NetworkCard item={item} />
                    </li>
                  ))}
                </ul>
              </>
            )}
            {result.next_cursor ? (
              <div className="flex justify-center py-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (result.next_cursor)
                      more.mutate({
                        id: result.search_id,
                        cursor: result.next_cursor,
                        generation: generation.current,
                      });
                  }}
                  disabled={more.isPending}
                >
                  {t("more")}
                  <ArrowLeft className="ltr:rotate-180" aria-hidden />
                </Button>
              </div>
            ) : null}
            {scope === "own" && own.length ? (
              <p className="text-muted hidden items-center justify-center gap-1.5 text-xs md:flex">
                <Kbd>j</Kbd>
                <Kbd>k</Kbd>
                {t("keysMove")}
                <Kbd>x</Kbd>
                {t("keysSelect")}
                <Kbd>p</Kbd>
                {t("keysPool")}
                <Kbd>t</Kbd>
                {t("keysTag")}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
      {poolRefs ? (
        <AddToPoolDialog
          refs={poolRefs}
          open
          onOpenChange={(open) => !open && setPoolRefs(null)}
          onDone={() => setSelected(new Set())}
        />
      ) : null}
      {saving ? (
        <SaveSearchDialog
          open
          onOpenChange={setSaving}
          query={query}
          scope={searchScope}
          filters={filters ?? {}}
        />
      ) : null}
    </div>
  );
}
