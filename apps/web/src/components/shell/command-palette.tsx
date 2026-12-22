"use client";

import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@resana/ui/command";
import { draftCopilotQuestion } from "@resana/ui/ai";
import { Dialog as DialogPrimitive } from "radix-ui";
import { Search, Sparkles, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { usePathname, useRouter } from "@/i18n/navigation";
import { suggestionsFor } from "@/lib/copilot";

import { NAV } from "./nav";
import { useSession } from "./session-context";

export function CommandPalette({
  open,
  onOpenChange,
  copilotUrl = null,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Core's copilot on the Resana Hire Stack; the menu then also hands questions to it. */
  copilotUrl?: string | null;
}) {
  const t = useTranslations();
  const { atLeast } = useSession();
  const canSearch = atLeast("recruiter");
  const groups = NAV.map((group) => ({
    ...group,
    items: group.items.filter((item) => !item.minRole || atLeast(item.minRole)),
  })).filter((group) => group.items.length);
  const lang = useLocale() === "fa" ? "fa" : "en";
  const pathname = usePathname();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const opener = useRef<HTMLElement | null>(null);
  const question = useRef<string | null>(null);
  const typed = query.trim();
  const go = (href: string) => {
    onOpenChange(false);
    setQuery("");
    router.push(href);
  };
  const ask = (goal: string) => {
    if (!copilotUrl) return;
    question.current = goal;
    onOpenChange(false);
    setQuery("");
  };
  return (
    <DialogPrimitive.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) setQuery("");
        onOpenChange(next);
      }}
    >
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="bg-ink-950/40 animate-fade fixed inset-0 z-50 backdrop-blur-[2px]" />
        <DialogPrimitive.Content
          className="rounded-card border-line bg-surface shadow-glow fixed inset-x-4 top-[12vh] z-50 mx-auto max-w-xl overflow-hidden border"
          onOpenAutoFocus={() => {
            opener.current =
              document.activeElement instanceof HTMLElement ? document.activeElement : null;
          }}
          onCloseAutoFocus={(event) => {
            if (opener.current?.isConnected) {
              event.preventDefault();
              opener.current.focus();
            }
            opener.current = null;
            const draft = question.current;
            question.current = null;
            if (draft) draftCopilotQuestion(draft);
          }}
        >
          <DialogPrimitive.Title className="sr-only">
            {t("shell.commandPlaceholder")}
          </DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">
            {t("shell.commandHint")}
          </DialogPrimitive.Description>
          <Command
            onKeyDown={(e) => {
              if (
                canSearch &&
                e.key === "Enter" &&
                query.trim().length > 1 &&
                !document.querySelector("[cmdk-item][data-selected=true]")
              ) {
                go(`/search?q=${encodeURIComponent(query.trim())}`);
              }
            }}
          >
            <CommandInput
              className="min-w-0 pe-11"
              value={query}
              onValueChange={setQuery}
              placeholder={t(
                copilotUrl ? "shell.commandPlaceholderAsk" : "shell.commandPlaceholder",
              )}
            />
            <CommandList className="max-h-[min(20rem,65dvh)]">
              <CommandEmpty>{t("shell.commandHint")}</CommandEmpty>
              {canSearch && query.trim().length > 1 ? (
                <CommandGroup heading={t("nav.search")}>
                  <CommandItem
                    value={`search ${query}`}
                    onSelect={() => go(`/search?q=${encodeURIComponent(query.trim())}`)}
                  >
                    <Search aria-hidden />
                    {t("shell.searchFor", { query: query.trim() })}
                  </CommandItem>
                </CommandGroup>
              ) : null}
              {copilotUrl ? (
                <CommandGroup heading={t("shell.askCopilot")}>
                  {typed.length > 1 ? (
                    <CommandItem
                      value={`copilot ${query}`}
                      onSelect={() => ask(typed)}
                      className="[&_svg]:text-fg"
                    >
                      <Sparkles aria-hidden />
                      <span dir="auto">{typed}</span>
                    </CommandItem>
                  ) : (
                    suggestionsFor(pathname, lang).map((goal) => (
                      <CommandItem
                        key={goal}
                        value={`copilot ${goal}`}
                        onSelect={() => ask(goal)}
                        className="[&_svg]:text-fg"
                      >
                        <Sparkles aria-hidden />
                        {goal}
                      </CommandItem>
                    ))
                  )}
                </CommandGroup>
              ) : null}
              {groups.map((group) => (
                <CommandGroup key={group.key} heading={t(`nav.groups.${group.key}`)}>
                  {group.items.map((item) => {
                    const Icon = item.icon;
                    return (
                      <CommandItem
                        key={item.href}
                        value={`${t(`nav.${item.key}`)} ${item.key}`}
                        onSelect={() => go(item.href)}
                      >
                        <Icon aria-hidden />
                        {t(`nav.${item.key}`)}
                      </CommandItem>
                    );
                  })}
                </CommandGroup>
              ))}
            </CommandList>
          </Command>
          <DialogPrimitive.Close
            aria-label={lang === "fa" ? "بستن جست‌وجو" : "Close search"}
            className="text-muted hover:text-fg absolute end-1 top-0.5 grid size-11 place-items-center rounded-lg focus-visible:outline-2"
          >
            <X size={18} aria-hidden />
          </DialogPrimitive.Close>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
