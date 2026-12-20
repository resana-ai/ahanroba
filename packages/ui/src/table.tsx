import type { ComponentProps } from "react";

import { cn } from "./cn";

export function Table({ className, ...props }: ComponentProps<"table">) {
  const name = props["aria-label"];
  return (
    <div
      tabIndex={0}
      role={name ? "region" : undefined}
      aria-label={name}
      data-slot="table-container"
      className="w-full overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2"
    >
      <table
        data-slot="table"
        className={cn("w-full border-separate border-spacing-0 text-sm", className)}
        {...props}
      />
    </div>
  );
}

export function THead({ className, ...props }: ComponentProps<"thead">) {
  return (
    <thead className={cn("[&_th]:bg-surface-2 [&_th]:sticky [&_th]:top-0", className)} {...props} />
  );
}

export function Th({ className, ...props }: ComponentProps<"th">) {
  return (
    <th
      className={cn(
        "border-line text-muted border-b px-4 py-2.5 text-start text-xs font-medium whitespace-nowrap first:rounded-ss-lg last:rounded-se-lg",
        className,
      )}
      {...props}
    />
  );
}

export function Tr({ className, ...props }: ComponentProps<"tr">) {
  return (
    <tr
      className={cn(
        "hover:bg-accent-soft/50 data-[selected=true]:bg-accent-soft transition-colors duration-100",
        className,
      )}
      {...props}
    />
  );
}

export function Td({ className, ...props }: ComponentProps<"td">) {
  return <td className={cn("border-line border-b px-4 py-3 align-middle", className)} {...props} />;
}
