"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { toast } from "@resana/ui/toast";
import { Copy, Eye, Mail, Phone } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { type Schemas } from "@/lib/api/client";
import { getJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

type Point = Schemas["ContactPointMasked"];
type Revealed = Schemas["ContactsOut"];

export function ContactsCard({ id, points }: { id: string; points: Point[] }) {
  const t = useTranslations("talent");
  const tc = useTranslations("common");
  const f = useFormat();
  const [revealed, setRevealed] = useState<Revealed | null>(null);
  const reveal = useAction({
    mutationFn: async () => (await getJson<Revealed>(`/v1/talent/${id}/contacts`)).data,
    onSuccess: (out) => setRevealed(out),
  });
  const copy = async (value: string) => {
    await navigator.clipboard.writeText(value);
    toast.success(tc("copied"));
  };
  const rows = revealed
    ? revealed.items.map((c) => ({
        id: c.id,
        type: c.type,
        value: c.value,
        bounced: c.bounced,
        verified: c.verified,
      }))
    : points.map((c) => ({
        id: c.id,
        type: c.type,
        value: c.masked,
        bounced: c.bounced,
        verified: c.verified,
      }));
  return (
    <Card>
      <CardHeader>
        <CardTitle icon={<Mail aria-hidden />}>{t("contacts")}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {rows.length === 0 ? <p className="text-muted text-sm">{t("noContacts")}</p> : null}
        <ul className="flex flex-col gap-2">
          {rows.map((c) => {
            const Icon = c.type === "email" ? Mail : Phone;
            return (
              <li key={c.id} className="flex items-center gap-2 text-sm">
                <Icon className="text-muted size-4 shrink-0" aria-hidden />
                <span className="latin min-w-0 flex-1 truncate" dir="ltr">
                  {c.value}
                </span>
                {c.bounced ? <Badge tone="danger">{t("bounced")}</Badge> : null}
                {revealed ? (
                  <Button
                    size="icon-sm"
                    variant="ghost"
                    onClick={() => copy(c.value)}
                    aria-label={`${t("copyValue")} ${c.value}`}
                  >
                    <Copy aria-hidden />
                  </Button>
                ) : null}
              </li>
            );
          })}
        </ul>
        {!revealed && rows.length ? (
          <>
            <Button
              variant="soft"
              size="sm"
              onClick={() => reveal.mutate(undefined)}
              disabled={reveal.isPending}
            >
              <Eye aria-hidden />
              {t("revealContacts")}
            </Button>
            <p className="text-muted text-xs">{t("revealHint")}</p>
          </>
        ) : null}
        {revealed ? (
          <p className="text-muted text-xs">
            {t("remainingToday", {
              count: revealed.remaining_today,
              formatted: f.n(revealed.remaining_today),
            })}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
