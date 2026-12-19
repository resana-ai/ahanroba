import type { ComponentProps } from "react";

import { cn } from "./cn";
import { SectionTitle, type SectionTitleProps } from "./section-title";

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section data-slot="card" className={cn("surface-card", className)} {...props} />;
}

export function CardHeader({ className, ...props }: ComponentProps<"header">) {
  return (
    <header className={cn("flex flex-col gap-1 p-5 pb-3 sm:p-6 sm:pb-3", className)} {...props} />
  );
}

export function CardTitle({ className, ...props }: SectionTitleProps) {
  return (
    <SectionTitle className={cn("text-base font-bold tracking-tight", className)} {...props} />
  );
}

export function CardDescription({ className, ...props }: ComponentProps<"p">) {
  return <p className={cn("text-muted text-sm", className)} {...props} />;
}

export function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("p-5 pt-0 sm:p-6 sm:pt-0", className)} {...props} />;
}

export function CardFooter({ className, ...props }: ComponentProps<"footer">) {
  return (
    <footer
      className={cn("border-line flex items-center gap-3 border-t px-5 py-4 sm:px-6", className)}
      {...props}
    />
  );
}
