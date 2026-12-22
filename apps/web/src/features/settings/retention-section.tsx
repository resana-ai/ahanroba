"use client";

import { Button } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { Input } from "@resana/ui/input";
import { Check } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ReadOnlyNote, Row, Section } from "./parts";
import { useOrgSettings } from "./use-settings";

function Editor({
  months,
  lead,
  onSave,
  saving,
}: {
  months: number;
  lead: number;
  onSave: (patch: { retention_months: number; re_permission_lead_days: number }) => void;
  saving: boolean;
}) {
  const t = useTranslations("settings.retention");
  const tc = useTranslations("common");
  const [retention, setRetention] = useState(months);
  const [leadDays, setLeadDays] = useState(lead);
  return (
    <Section title={t("title")} description={t("hint")}>
      <Row label={t("months")} hint={t("monthsHint")} htmlFor="rt-months">
        <Input
          id="rt-months"
          type="number"
          inputMode="numeric"
          min={3}
          max={24}
          value={retention}
          onChange={(e) => setRetention(Number(e.target.value))}
        />
      </Row>
      <Row label={t("lead")} hint={t("leadHint")} htmlFor="rt-lead">
        <Input
          id="rt-lead"
          type="number"
          inputMode="numeric"
          min={7}
          max={180}
          value={leadDays}
          onChange={(e) => setLeadDays(Number(e.target.value))}
        />
      </Row>
      <div className="flex justify-end">
        <Button
          variant="primary"
          disabled={
            saving ||
            (retention === months && leadDays === lead) ||
            retention < 3 ||
            retention > 24 ||
            leadDays < 7 ||
            leadDays > 180
          }
          onClick={() => onSave({ retention_months: retention, re_permission_lead_days: leadDays })}
        >
          <Check aria-hidden />
          {tc("save")}
        </Button>
      </div>
    </Section>
  );
}

export function RetentionSection({ editable }: { editable: boolean }) {
  const { query, settings, save } = useOrgSettings(editable);
  if (!editable) return <ReadOnlyNote />;
  if (query.isLoading || !settings) return <Skeleton className="rounded-card h-48" />;
  return (
    <Editor
      key={query.data?.etag ?? "0"}
      months={settings.retention_months}
      lead={settings.re_permission_lead_days}
      saving={save.isPending}
      onSave={(p) => save.mutate(p)}
    />
  );
}
