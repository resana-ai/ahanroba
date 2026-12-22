"use client";

import { Button } from "@resana/ui/button";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { Table, Td, Th, THead, Tr } from "@resana/ui/table";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useState } from "react";

import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";
import { DateField } from "@/components/date-field";

import { Section } from "./parts";

type Entry = Schemas["OffLimitsOut"];

export function OffLimitsSection({ editable }: { editable: boolean }) {
  const t = useTranslations("settings.offLimits");
  const tc = useTranslations("common");
  const f = useFormat();
  const list = useQuery({
    queryKey: ["off-limits"],
    queryFn: async () => (await api.GET("/v1/off-limits")).data ?? [],
  });
  const [company, setCompany] = useState("");
  const [reason, setReason] = useState("");
  const [until, setUntil] = useState("");
  const add = useAction({
    mutationFn: () =>
      sendJson<Entry>("POST", "/v1/off-limits", {
        company_name: company.trim(),
        reason: reason.trim() || null,
        until: until ? new Date(until).toISOString() : null,
      }),
    invalidate: [["off-limits"]],
    success: t("added"),
    onSuccess: () => {
      setCompany("");
      setReason("");
      setUntil("");
    },
  });
  const remove = useAction({
    mutationFn: (id: string) => sendJson<void>("DELETE", `/v1/off-limits/${id}`),
    invalidate: [["off-limits"]],
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (company.trim().length >= 2) add.mutate(undefined);
  };
  return (
    <Section title={t("title")} description={t("hint")}>
      {editable ? (
        <form
          onSubmit={submit}
          className="rounded-control border-line bg-surface-2/40 grid gap-3 border p-3 sm:grid-cols-[1fr_1fr_10rem_auto] sm:items-end"
        >
          <Field label={t("company")} htmlFor="ol-company" required>
            <Input
              id="ol-company"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              minLength={2}
              maxLength={200}
              required
            />
          </Field>
          <Field label={t("reason")} htmlFor="ol-reason">
            <Input
              id="ol-reason"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              maxLength={300}
            />
          </Field>
          <Field label={t("until")} htmlFor="ol-until">
            <DateField
              id="ol-until"
              value={until}
              min={new Date().toISOString().slice(0, 10)}
              onChange={setUntil}
            />
          </Field>
          <Button
            type="submit"
            variant="primary"
            disabled={company.trim().length < 2 || add.isPending}
          >
            <Plus aria-hidden />
            {tc("add")}
          </Button>
        </form>
      ) : null}
      {list.isLoading ? <Skeleton className="h-32" /> : null}
      {list.data?.length === 0 ? <EmptyState art="inbox" title={t("empty")} /> : null}
      {list.data?.length ? (
        <div className="rounded-control border-line overflow-x-auto border">
          <Table>
            <THead>
              <tr>
                <Th>{t("company")}</Th>
                <Th>{t("reason")}</Th>
                <Th>{t("until")}</Th>
                {editable ? <Th className="w-12">{tc("actions")}</Th> : null}
              </tr>
            </THead>
            <tbody>
              {list.data.map((e) => (
                <Tr key={e.id}>
                  <Td className="font-medium">{e.company_name}</Td>
                  <Td className="text-muted text-sm">{e.reason ?? "—"}</Td>
                  <Td className="text-xs whitespace-nowrap">
                    {e.until ? f.date(e.until) : t("noExpiry")}
                  </Td>
                  {editable ? (
                    <Td>
                      <Button
                        size="icon-sm"
                        variant="ghost"
                        onClick={() => remove.mutate(e.id)}
                        aria-label={t("remove", { company: e.company_name })}
                      >
                        <Trash2 aria-hidden />
                      </Button>
                    </Td>
                  ) : null}
                </Tr>
              ))}
            </tbody>
          </Table>
        </div>
      ) : null}
    </Section>
  );
}
