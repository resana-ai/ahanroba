"use client";

import { Toaster } from "@resana/ui/toast";
import { TooltipProvider } from "@resana/ui/tooltip";
import type { ReactNode } from "react";

import { QueryScope } from "./query-scope";
import { ServiceWorker } from "./service-worker";
import { ThemeProvider, useTheme } from "./theme";

function ThemedToaster({ dir }: { dir: "rtl" | "ltr" }) {
  const { resolved } = useTheme();
  return <Toaster dir={dir} theme={resolved} />;
}

export function Providers({ children, locale }: { children: ReactNode; locale: string }) {
  const dir = locale === "fa" ? "rtl" : "ltr";
  return (
    <QueryScope>
      <ThemeProvider>
        <TooltipProvider delayDuration={250}>
          {children}
          <ThemedToaster dir={dir} />
          <ServiceWorker />
        </TooltipProvider>
      </ThemeProvider>
    </QueryScope>
  );
}
