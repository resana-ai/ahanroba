"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { RadioCard, RadioGroup } from "@resana/ui/toggles";
import { toast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { Plus, UsersRound, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { api, type Schemas, sendJson } from "@/lib/api/client";
import { useFormat } from "@/lib/format";
import { useAction } from "@/lib/use-api";

export function usePools() {
  return useQuery({
    queryKey: ["pools"],
    queryFn: async () => (await api.GET("/v1/pools")).data ?? [],
  });
}

export function AddToPoolDialog({
  refs,
  open,
  onOpenChange,
  onDone,
}: {
  refs: string[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDone?: () => void;
}) {
  const t = useTranslations("pools");
  const tc = useTranslations("common");
  const f = useFormat();
  const pools = usePools();
  const [poolId, setPoolId] = useState<string>("");
  const [name, setName] = useState("");
  const add = useAction({
    mutationFn: async () => {
      let target = poolId;
      if (!target) {
        const created = await sendJson<Schemas["PoolOut"]>("POST", "/v1/pools", {
          name: name.trim(),
          visibility: "team",
        });
        target = created.id;
      }
      return sendJson<Schemas["MembersAdded"]>("POST", `/v1/pools/${target}/members`, {
        talent_refs: refs,
      });
    },
    invalidate: [["pools"], ["pool"]],
    onSuccess: (out) => {
      const skipped = out.skipped.length;
      toast.success(t("added", { count: out.added.length }), {
        description: skipped
          ? `${t("skipped", { count: skipped })} — ${f.list([...new Set(out.skipped.map((s) => s.reason ?? ""))].map((r) => (t.has(`skipReason.${r}`) ? t(`skipReason.${r}`) : r)))}`
          : undefined,
      });
      setName("");
      setPoolId("");
      onOpenChange(false);
      onDone?.();
    },
  });
  const ready = Boolean(poolId) || name.trim().length > 1;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={t("addToTitle", { count: refs.length })} closeLabel={tc("close")}>
        <div className="flex flex-col gap-4">
          {pools.isLoading ? <Skeleton className="h-24" /> : null}
          {pools.data?.length ? (
            <RadioGroup
              value={poolId}
              onValueChange={(v) => {
                setPoolId(v);
                setName("");
              }}
              aria-label={t("pick")}
              className="grid max-h-72 gap-2 overflow-y-auto p-1"
            >
              {pools.data.map((pool) => (
                <RadioCard key={pool.id} value={pool.id}>
                  <span className="flex w-full items-center justify-between gap-2">
                    <span className="flex items-center gap-2 font-medium">
                      <UsersRound className="text-accent size-4" aria-hidden />
                      {pool.name}
                    </span>
                    <span className="text-muted text-xs">
                      {t("members", { count: pool.member_count })}
                    </span>
                  </span>
                </RadioCard>
              ))}
            </RadioGroup>
          ) : null}
          <Field label={pools.data?.length ? t("orCreate") : t("newName")} htmlFor="new-pool">
            <Input
              id="new-pool"
              value={name}
              placeholder={t("namePlaceholder")}
              onChange={(e) => {
                setName(e.target.value);
                if (e.target.value) setPoolId("");
              }}
            />
          </Field>
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            <X aria-hidden />
            {tc("cancel")}
          </Button>
          <Button
            variant="primary"
            disabled={!ready || add.isPending}
            onClick={() => add.mutate(undefined)}
          >
            {poolId ? null : <Plus aria-hidden />}
            {poolId ? t("add") : t("createAndAdd")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
