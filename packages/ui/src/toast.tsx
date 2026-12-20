"use client";

import { Toaster as Sonner, toast } from "sonner";

export function Toaster({
  dir = "ltr",
  theme = "system",
}: {
  dir?: "rtl" | "ltr";
  theme?: "light" | "dark" | "system";
}) {
  return (
    <Sonner
      dir={dir}
      theme={theme}
      position={dir === "rtl" ? "bottom-left" : "bottom-right"}
      toastOptions={{
        classNames: {
          toast: "!rounded-card !border !border-line !bg-surface !text-fg !shadow-glow !font-sans",
          description: "!text-muted",
        },
      }}
    />
  );
}

export { toast };
