import type { ComponentProps, CSSProperties, ReactNode } from "react";

import { cn } from "./cn";
import type { IllustrationName } from "./illustration";
import { AhanrobaMark, ResanaMark } from "./product-icon";
import { DeviceArt } from "./iso/device-art";
import type { Device } from "./iso/devices";
import { wordsOf } from "./section-title";
import { topicDevice } from "./topics";

export function Skeleton({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      aria-hidden
      className={cn(
        "animate-shimmer rounded-lg bg-[linear-gradient(90deg,var(--line),color-mix(in_oklab,var(--line)_40%,transparent),var(--line))] bg-[length:200%_100%]",
        className,
      )}
      {...props}
    />
  );
}

export function Spinner({
  label,
  size = 28,
  className,
}: {
  label: string;
  size?: number;
  className?: string;
}) {
  return (
    <span
      role="status"
      className={cn("text-muted inline-flex items-center gap-2 text-sm", className)}
    >
      <ResanaMark size={size} animated title="" />
      <span className="sr-only">{label}</span>
    </span>
  );
}

type EmptyStateProps = {
  title: ReactNode;
  /** "h1" when the message is the whole page. */
  heading?: "h1" | "h3";
  description?: ReactNode;
  action?: ReactNode;
  art?: IllustrationName;
  /** The isometric device to draw. */
  device?: Device;
  className?: string;
};

/** The device for each drawing a page may ask for by name. */
const drawn: Partial<Record<IllustrationName, Device>> = {
  calendar: "meeting",
  search: "search",
  people: "people",
  document: "review",
  chart: "metrics",
  plane: "mail",
  shield: "shield",
  spark: "agent",
};

export function EmptyState({
  title,
  heading: Heading = "h3",
  description,
  action,
  art,
  device,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "rounded-card border-line flex flex-col items-center justify-center gap-3 border border-dashed px-6 py-12 text-center",
        className,
      )}
    >
      <DeviceArt
        device={device ?? topicDevice(wordsOf(title)) ?? (art && drawn[art]) ?? "search"}
      />
      <Heading className="text-base font-bold">{title}</Heading>
      {description ? (
        <p className="text-muted max-w-md text-sm text-pretty">{description}</p>
      ) : null}
      {action ? <div className="mt-2 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  title,
  description,
  action,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div
      role="alert"
      className="rounded-card border-red-copper/30 bg-red-copper/5 flex flex-col items-center gap-2 border px-6 py-10 text-center"
    >
      <h3 className="text-danger text-base font-bold">{title}</h3>
      {description ? <p className="text-muted max-w-md text-sm">{description}</p> : null}
      {action}
    </div>
  );
}

export function Progress({
  value,
  max = 100,
  label,
  className,
}: {
  value: number;
  max?: number;
  label?: string;
  className?: string;
}) {
  const pct = max > 0 ? Math.min(100, Math.max(0, (value / max) * 100)) : 0;
  return (
    <div
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={max}
      aria-valuenow={value}
      aria-label={label}
      className={cn("bg-line h-2 w-full overflow-hidden rounded-full", className)}
    >
      <div
        className="bg-flow h-full rounded-full transition-[width] duration-500 ease-[var(--ease-flow)]"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

export function Kbd({ className, ...props }: ComponentProps<"kbd">) {
  return (
    <kbd
      className={cn(
        "latin border-line bg-surface-2 text-muted inline-flex h-5 min-w-5 items-center justify-center rounded-md border px-1 text-[0.7rem] font-medium",
        className,
      )}
      {...props}
    />
  );
}

export function Separator({ className, ...props }: ComponentProps<"hr">) {
  return <hr className={cn("border-line border-0 border-t", className)} {...props} />;
}

export function Avatar({
  name,
  size = 36,
  className,
}: {
  name: string;
  size?: number;
  className?: string;
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join("‌");
  const hue = [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full font-semibold [color:hsl(var(--avatar-hue)_60%_25%)] [background:hsl(var(--avatar-hue)_70%_50%/0.14)] dark:[color:hsl(var(--avatar-hue)_70%_76%)]",
        className,
      )}
      style={
        {
          width: size,
          height: size,
          fontSize: size * 0.38,
          "--avatar-hue": hue,
        } as CSSProperties
      }
    >
      {initials}
    </span>
  );
}

export function LoadingScreen({ label }: { label: string }) {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-4">
      <ResanaMark size={44} animated title="" />
      <p className="text-muted text-sm">{label}</p>
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  accent,
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  accent?: "sky" | "copper" | "violet" | "success";
}) {
  const dot = {
    sky: "bg-sky",
    copper: "bg-copper",
    violet: "bg-violet",
    success: "bg-success",
  }[accent ?? "sky"];
  return (
    <div className="surface-card p-4 sm:p-5">
      <p className="text-muted flex items-center gap-2 text-xs sm:text-sm">
        <span aria-hidden className={cn("size-1.5 rounded-full", dot)} />
        {label}
      </p>
      <p className="mt-2 text-2xl font-semibold">{value}</p>
      {hint ? <p className="text-muted mt-1 text-xs">{hint}</p> : null}
    </div>
  );
}

export { AhanrobaMark };
