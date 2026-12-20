"use client";

import { Check, Minus } from "lucide-react";
import {
  Checkbox as CheckboxPrimitive,
  RadioGroup as RadioPrimitive,
  Switch as SwitchPrimitive,
} from "radix-ui";
import type { ComponentProps } from "react";

import { cn } from "./cn";

export function Switch({ className, ...props }: ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      className={cn(
        "peer border-line bg-ink-200 dark:bg-ink-700 data-[state=checked]:bg-fg inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border transition-colors duration-150 data-[state=checked]:border-transparent",
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb className="data-[state=checked]:bg-bg block size-5 rounded-full bg-white shadow transition-transform duration-150 ltr:translate-x-0.5 ltr:data-[state=checked]:translate-x-[1.3rem] rtl:-translate-x-0.5 rtl:data-[state=checked]:-translate-x-[1.3rem]" />
    </SwitchPrimitive.Root>
  );
}

export function Checkbox({ className, ...props }: ComponentProps<typeof CheckboxPrimitive.Root>) {
  return (
    <CheckboxPrimitive.Root
      className={cn(
        "peer border-ink-400/60 bg-surface flex size-[1.125rem] shrink-0 items-center justify-center rounded-[0.35rem] border transition-colors duration-150 data-[state=checked]:border-transparent data-[state=checked]:bg-[var(--accent-solid)] data-[state=indeterminate]:border-transparent data-[state=indeterminate]:bg-[var(--accent-solid)]",
        className,
      )}
      {...props}
    >
      <CheckboxPrimitive.Indicator className="dark:text-ink-950 text-white">
        {props.checked === "indeterminate" ? (
          <Minus className="size-3.5" strokeWidth={3} />
        ) : (
          <Check className="size-3.5" strokeWidth={3} />
        )}
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  );
}

export const RadioGroup = RadioPrimitive.Root;

export function RadioCard({
  className,
  children,
  ...props
}: ComponentProps<typeof RadioPrimitive.Item>) {
  return (
    <RadioPrimitive.Item
      className={cn(
        "rounded-control border-line bg-surface hover:border-ink-400/60 data-[state=checked]:border-accent data-[state=checked]:ring-accent/15 flex w-full cursor-pointer flex-col items-start gap-1 border p-3 text-start text-sm transition duration-150 data-[state=checked]:ring-4",
        className,
      )}
      {...props}
    >
      {children}
    </RadioPrimitive.Item>
  );
}
