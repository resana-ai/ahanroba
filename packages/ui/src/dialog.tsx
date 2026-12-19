"use client";

import { X } from "lucide-react";
import { Dialog as DialogPrimitive } from "radix-ui";
import type { ComponentProps, ReactNode } from "react";

import { cn } from "./cn";

export const Dialog = DialogPrimitive.Root;
export const DialogTrigger = DialogPrimitive.Trigger;
export const DialogClose = DialogPrimitive.Close;

type ContentProps = Omit<ComponentProps<typeof DialogPrimitive.Content>, "title"> & {
  title: ReactNode;
  description?: ReactNode;
  side?: "center" | "end";
  closeLabel: string;
};

export function DialogContent({
  className,
  children,
  title,
  description,
  side = "center",
  closeLabel,
  ...props
}: ContentProps) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay
        data-slot="dialog-scrim"
        className="bg-ink-950/40 animate-fade fixed inset-0 z-50 backdrop-blur-[2px]"
      />
      <DialogPrimitive.Content
        data-slot="dialog-panel"
        className={cn(
          "bg-surface text-fg shadow-glow fixed z-50 flex flex-col outline-none",
          side === "center"
            ? "rounded-card border-line animate-rise inset-x-4 top-[8vh] mx-auto max-h-[84vh] max-w-lg border"
            : "border-line animate-fade inset-y-0 end-0 w-full max-w-xl border-s",
          className,
        )}
        {...props}
        onEscapeKeyDown={(event) => {
          const target = event.target instanceof Element ? event.target : null;
          const nested = target?.closest(".rrf")?.querySelector('.rrf-open[aria-expanded="true"]');
          if (nested || target?.closest('[data-drafting="true"]')) {
            event.preventDefault();
            return;
          }
          props.onEscapeKeyDown?.(event);
        }}
      >
        <div className="border-line flex items-start justify-between gap-4 border-b p-5">
          <div className="flex flex-col gap-1">
            <DialogPrimitive.Title className="text-lg font-bold">{title}</DialogPrimitive.Title>
            {description ? (
              <DialogPrimitive.Description className="text-muted text-sm">
                {description}
              </DialogPrimitive.Description>
            ) : (
              <DialogPrimitive.Description className="sr-only">{title}</DialogPrimitive.Description>
            )}
          </div>
          <DialogPrimitive.Close
            className="text-muted hover:bg-accent-soft hover:text-fg rounded-full p-1.5 transition"
            aria-label={closeLabel}
          >
            <X className="size-5" aria-hidden />
          </DialogPrimitive.Close>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}

export function DialogFooter({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      className={cn("mt-6 flex flex-wrap items-center justify-end gap-2", className)}
      {...props}
    />
  );
}
