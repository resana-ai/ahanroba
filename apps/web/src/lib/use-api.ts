"use client";

import { toast } from "@resana/ui/toast";
import { useMutation, type UseMutationOptions, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";

import { ApiError } from "./api/client";

export function useProblemToast() {
  const t = useTranslations("errors");
  return (error: unknown) => {
    if (error instanceof ApiError) {
      const known = t.has(error.slug) ? t(error.slug) : null;
      toast.error(known ?? error.problem.title, { description: error.problem.detail ?? undefined });
      return;
    }
    toast.error(t("generic"));
  };
}

export function useAction<TData, TVars>(
  options: UseMutationOptions<TData, unknown, TVars> & {
    invalidate?: unknown[][];
    success?: string;
  },
) {
  const client = useQueryClient();
  const onProblem = useProblemToast();
  const { invalidate, success, onSuccess, onError, ...rest } = options;
  return useMutation<TData, unknown, TVars>({
    ...rest,
    onSuccess: async (data, vars, ctx, meta) => {
      if (success) toast.success(success);
      await Promise.all(
        (invalidate ?? []).map((key) => client.invalidateQueries({ queryKey: key })),
      );
      await onSuccess?.(data, vars, ctx, meta);
    },
    onError: (error, vars, ctx, meta) => {
      onProblem(error);
      onError?.(error, vars, ctx, meta);
    },
  });
}
