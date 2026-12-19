import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

import { cn } from "./cn";

export const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap [&_svg]:size-3",
  {
    variants: {
      tone: {
        neutral: "border-line bg-surface-2 text-muted",
        sky: "border-sky/30 bg-sky/10 text-sky-700 dark:text-sky",
        copper: "border-copper/40 bg-copper/10 text-copper-700 dark:text-copper",
        violet: "border-violet/30 bg-violet/10 text-violet-700 dark:text-violet-300",
        success: "border-success/30 bg-success/10 text-success-700 dark:text-success-300",
        danger: "border-red-copper/40 bg-red-copper/10 text-danger",
        flow: "border-transparent bg-flow text-white rtl:bg-flow-rtl",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export type BadgeProps = ComponentProps<"span"> & VariantProps<typeof badgeVariants>;

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
