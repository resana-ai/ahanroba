import { cn } from "@resana/ui/cn";
import type { Device } from "@resana/ui/iso/devices";
import { PageArt } from "@resana/ui/page-art";
import type { ReactNode } from "react";

import { RouteTile } from "@/components/shell/sidebar";

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
  className,
  device,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
  className?: string;
  device?: Device | false;
}) {
  return (
    <div
      className={cn(
        "mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between",
        className,
      )}
    >
      <div className="flex min-w-0 items-center gap-4">
        <PageArt
          title={title}
          description={description}
          device={device}
          otherwise={<RouteTile className="max-sm:hidden" />}
        />
        <div className="flex min-w-0 flex-col gap-1.5">
          {eyebrow ? <div className="text-accent text-xs font-medium">{eyebrow}</div> : null}
          <h1 className="text-2xl font-bold tracking-tight text-balance sm:text-3xl">{title}</h1>
          {description ? (
            <p className="text-muted max-w-2xl text-sm text-pretty">{description}</p>
          ) : null}
        </div>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}
