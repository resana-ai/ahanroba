"use client";

import { Tabs as TabsPrimitive } from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "./cn";

export const Tabs = TabsPrimitive.Root;

export function TabsList({ className, ...props }: ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      className={cn(
        "rounded-control border-line bg-surface-2 inline-flex w-full max-w-full flex-wrap items-stretch gap-1 border p-1 sm:w-auto",
        className,
      )}
      {...props}
    />
  );
}

export function TabsTrigger({ className, ...props }: ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      className={cn(
        "text-muted hover:text-fg data-[state=active]:bg-surface data-[state=active]:text-fg data-[state=active]:shadow-soft inline-flex min-h-11 min-w-0 flex-[1_1_8rem] items-center justify-center gap-1.5 rounded-lg px-2 py-1 text-sm font-medium [overflow-wrap:anywhere] transition duration-150 sm:min-h-10 sm:flex-auto sm:px-3 [&_svg]:me-0 [&_svg]:size-4",
        className,
      )}
      {...props}
    />
  );
}

export function TabsContent({ className, ...props }: ComponentProps<typeof TabsPrimitive.Content>) {
  return (
    <TabsPrimitive.Content className={cn("animate-fade mt-4 outline-none", className)} {...props} />
  );
}
