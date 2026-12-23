"use client";

import { useEffect } from "react";

export function useHotkeys(
  bindings: Record<string, (event: KeyboardEvent) => void>,
  enabled = true,
) {
  useEffect(() => {
    if (!enabled) return;
    const handler = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || event.altKey) return;
      const target = event.target instanceof Element ? event.target : null;
      if (target?.closest('[role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"]'))
        return;
      const combo = `${event.metaKey || event.ctrlKey ? "mod+" : ""}${event.key.toLowerCase()}`;
      const fn = bindings[combo];
      if (!fn) return;
      if (
        !combo.startsWith("mod+") &&
        target?.closest(
          'a[href], button, input, textarea, select, summary, [contenteditable]:not([contenteditable="false"]), [role="button"], [role="checkbox"], [role="combobox"], [role="textbox"], [role="tab"]',
        )
      )
        return;
      event.preventDefault();
      fn(event);
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [bindings, enabled]);
}
