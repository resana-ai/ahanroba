"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Popover, PopoverContent, PopoverTrigger } from "@resana/ui/popover";
import { useQuery } from "@tanstack/react-query";
import { Bell, BellRing, CircleCheck } from "lucide-react";
import { useTranslations } from "next-intl";

import { Link } from "@/i18n/navigation";
import { api, sendJson, type Schemas } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Notification = Schemas["NotificationOut"];

export function Notifications() {
  const t = useTranslations("shell");
  const f = useFormat();
  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: async () =>
      (await api.GET("/v1/notifications", { params: { query: { limit: 30 } } })).data ?? [],
    refetchInterval: 60_000,
  });
  const unread = (data ?? []).filter((n: Notification) => !n.read_at).length;
  const markAll = useAction({
    mutationFn: () => sendJson("POST", "/v1/notifications/read", { ids: null }),
    invalidate: [["notifications"]],
  });
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" aria-label={t("notifications")} className="relative">
          {unread ? <BellRing aria-hidden /> : <Bell aria-hidden />}
          {unread ? (
            <span className="num bg-danger-700 absolute end-1.5 top-1.5 flex min-w-4 items-center justify-center rounded-full px-1 text-[0.6rem] leading-4 font-bold text-white">
              {f.n(unread)}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 p-0">
        <div className="border-line flex items-center justify-between border-b px-4 py-3">
          <p className="text-sm font-bold">{t("notifications")}</p>
          {unread ? (
            <Button variant="link" size="sm" onClick={() => markAll.mutate(undefined)}>
              <CircleCheck aria-hidden />
              {t("markAllRead")}
            </Button>
          ) : null}
        </div>
        <ul className="max-h-[26rem] scrollbar-thin overflow-y-auto">
          {(data ?? []).length === 0 ? (
            <li className="text-muted px-4 py-10 text-center text-sm">{t("noNotifications")}</li>
          ) : null}
          {(data ?? []).map((n: Notification) => (
            <li key={n.id} className="border-line border-b last:border-0">
              <Link
                href={n.link ?? "/"}
                className={cn(
                  "hover:bg-accent-soft flex gap-3 px-4 py-3 transition-colors",
                  !n.read_at && "bg-sky/5",
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    "mt-2 size-2 shrink-0 rounded-full",
                    n.read_at ? "bg-transparent" : "bg-flow",
                  )}
                />
                <span className="flex flex-col gap-0.5">
                  <span className="text-sm font-medium">{n.title}</span>
                  {n.body ? <span className="text-muted text-xs">{n.body}</span> : null}
                  <span className="text-muted text-[0.7rem]">{f.ago(n.created_at)}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}
