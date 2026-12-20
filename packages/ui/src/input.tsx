import type { ComponentProps } from "react";

import { cn } from "./cn";

export const controlClass =
  "w-full rounded-control border border-line bg-surface px-3 text-sm text-fg shadow-[inset_0_1px_0_rgb(11_16_32/0.02)] transition-[border-color,box-shadow] duration-150 placeholder:text-muted/80 hover:border-ink-400/50 focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-accent/20 disabled:cursor-not-allowed disabled:opacity-60 aria-[invalid=true]:border-red-copper aria-[invalid=true]:ring-red-copper/15";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input data-slot="input" className={cn(controlClass, "h-10", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(controlClass, "min-h-24 py-2 leading-7", className)}
      {...props}
    />
  );
}
