"use client";

import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Search, X } from "lucide-react";
import { useLocale } from "next-intl";
import { useState } from "react";

import { useSession } from "@/components/shell/session-context";
import { sendJson } from "@/lib/api/client";

type Queue = "unknown" | "retention" | "dsr" | "late" | "today" | "blocked" | "renew";
type Batch<T> = { items: T[]; next_cursor?: string | null };
const size = 25;

export function useQueueSearch<T>(queue: Queue) {
  const locale = useLocale();
  const { user, org } = useSession();
  const [phrase, setPhrase] = useState("");
  const [history, setHistory] = useState<string[]>([]);
  const admin = ["unknown", "retention", "dsr"].includes(queue);
  const request = useQuery({
    queryKey: [
      admin ? "compliance" : "daily-actions",
      queue,
      org?.id,
      user.sub,
      locale,
      phrase,
      history,
    ],
    gcTime: 0,
    retry: false,
    refetchInterval: queue === "dsr" ? 60_000 : 120_000,
    queryFn: async (): Promise<Batch<T>> => {
      const body = { queue, q: phrase };
      if (admin) {
        const rows = await sendJson<T[]>("POST", "/v1/compliance/queue/search", {
          ...body,
          offset: history.length * size,
          limit: size + 1,
        });
        return {
          items: rows.slice(0, size),
          next_cursor: rows.length > size ? String(history.length + 1) : null,
        };
      }
      return sendJson<Batch<T>>("POST", "/v1/follow-ups/search", {
        ...body,
        cursor: history.at(-1),
        limit: size,
      });
    },
  });
  const next = request.data?.next_cursor;
  return {
    items: request.isError ? [] : (request.data?.items ?? []),
    loading: request.isPending,
    error: request.isError,
    retry: () => void request.refetch(),
    phrase,
    search: (q: string) => {
      setHistory([]);
      setPhrase(q.trim());
    },
    page: history.length + 1,
    back: history.length ? () => setHistory(history.slice(0, -1)) : undefined,
    more: next ? () => setHistory([...history, next]) : undefined,
  };
}

export type QueueControl = ReturnType<typeof useQueueSearch<unknown>>;

export function QueueSearch({
  list,
  placeholder,
  onInteract,
}: {
  list: QueueControl;
  placeholder: string;
  onInteract?: () => void;
}) {
  const fa = useLocale() === "fa";
  const [text, setText] = useState(list.phrase);
  const number = new Intl.NumberFormat(fa ? "fa" : "en");
  const label = fa ? "جست‌وجو در همهٔ صفحه‌ها" : "Search all pages";
  const apply = (q: string) => {
    onInteract?.();
    setText(q.trim());
    list.search(q);
    if (list.error && list.phrase === q.trim() && list.page === 1) list.retry();
  };
  const inputChanged = text.trim() !== list.phrase;
  return (
    <div className="grid gap-2 py-2 text-sm">
      <form
        className="flex flex-wrap items-center gap-2"
        role="search"
        aria-label={label}
        onSubmit={(event) => {
          event.preventDefault();
          apply(text);
        }}
      >
        <Input
          type="search"
          dir="auto"
          autoComplete="off"
          maxLength={100}
          placeholder={placeholder}
          aria-label={label}
          className="min-w-40 flex-1"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            if (!event.target.value) apply("");
          }}
        />
        <Button type="submit" size="sm" variant="outline">
          <Search aria-hidden />
          {label}
        </Button>
        {text || list.phrase ? (
          <Button type="button" size="sm" variant="ghost" onClick={() => apply("")}>
            <X aria-hidden />
            {fa ? "پاک کردن" : "Clear search"}
          </Button>
        ) : null}
      </form>
      <div className="flex flex-wrap items-center gap-2">
        {list.back && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={list.loading}
            onClick={() => {
              onInteract?.();
              setText(list.phrase);
              list.back?.();
            }}
          >
            <ChevronLeft aria-hidden className="rtl:rotate-180" />
            {fa ? "صفحهٔ قبل" : "Previous results"}
          </Button>
        )}
        <span role="status" className="text-muted break-all">
          {list.phrase && <bdi>“{list.phrase}” · </bdi>}
          {list.loading
            ? fa
              ? "در حال دریافت…"
              : "Loading…"
            : list.error
              ? fa
                ? "دریافت فهرست ناموفق بود"
                : "Could not load this list"
              : (fa ? "صفحهٔ " : "Page ") +
                number.format(list.page) +
                " · " +
                (list.items.length
                  ? number.format(list.items.length) +
                    (fa ? " مورد" : list.items.length === 1 ? " result" : " results")
                  : fa
                    ? "موردی پیدا نشد"
                    : "No matches")}
        </span>
        {list.error && (
          <Button type="button" variant="outline" size="sm" onClick={list.retry}>
            {fa ? "تلاش دوباره" : "Retry"}
          </Button>
        )}
        {list.more && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={list.loading || list.error}
            onClick={() => {
              onInteract?.();
              setText(list.phrase);
              list.more?.();
            }}
          >
            {fa ? "صفحهٔ بعد" : "Next results"}
            <ChevronRight aria-hidden className="rtl:rotate-180" />
          </Button>
        )}
        {inputChanged && (
          <span className="text-muted">
            {fa ? "برای اعمال جست‌وجو اینتر را بزنید." : "Press Enter to apply the search."}
          </span>
        )}
      </div>
    </div>
  );
}
