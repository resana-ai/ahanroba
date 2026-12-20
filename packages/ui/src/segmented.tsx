"use client";

import { ToggleGroup } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "./cn";

export function Segmented({
  value,
  onValueChange,
  className,
  children,
  "aria-label": label,
}: {
  value: string;
  onValueChange: (value: string) => void;
  className?: string;
  children: ReactNode;
  "aria-label": string;
}) {
  return (
    <ToggleGroup.Root
      type="single"
      value={value}
      onValueChange={(next) => {
        if (next) onValueChange(next);
      }}
      aria-label={label}
      className={cn(
        "rounded-control border-line bg-surface-2 inline-flex max-w-full items-center gap-1 overflow-x-auto border p-1",
        className,
      )}
    >
      {children}
    </ToggleGroup.Root>
  );
}

export function SegmentedItem({ className, ...props }: ComponentProps<typeof ToggleGroup.Item>) {
  return (
    <ToggleGroup.Item
      className={cn(
        "text-muted hover:text-fg data-[state=on]:bg-surface data-[state=on]:text-fg data-[state=on]:shadow-soft inline-flex h-8 shrink-0 items-center gap-2 rounded-lg px-3 text-sm font-medium whitespace-nowrap transition duration-150 [&_svg]:size-4",
        className,
      )}
      {...props}
    />
  );
}
