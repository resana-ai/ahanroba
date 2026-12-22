"use client";

import { CopilotDock } from "@resana/ui/ai";
import { Button } from "@resana/ui/button";
import { WorkspaceAssistant, assistantWorkspace } from "@/components/workspace-assistant";
import { Kbd } from "@resana/ui/feedback";
import { Dialog as DialogPrimitive } from "radix-ui";
import { Menu as MenuIcon, PanelLeft, Search, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type ReactNode, useMemo, useState } from "react";

import { usePathname } from "@/i18n/navigation";
import { suggestionsFor } from "@/lib/copilot";
import { useHotkeys } from "@/lib/hotkeys";

import { CommandPalette } from "./command-palette";
import { CopilotStrip } from "./copilot-strip";
import { Notifications } from "./notifications";
import { type ClientSession, SessionProvider } from "./session-context";
import { Brand, SidebarNav } from "./sidebar";
import { UserMenu } from "./user-menu";

export function AppShell({
  session,
  copilotUrl = null,
  agentEnabled = false,
  children,
}: {
  session: ClientSession;
  /** Core's copilot on the Resana Hire Stack; ⌘K then also hands questions to Resana Copilot. */
  copilotUrl?: string | null;
  agentEnabled?: boolean;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const [expanded, setExpanded] = useState(true);
  const [palette, setPalette] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const bindings = useMemo(
    () => ({
      "mod+k": () => setPalette(true),
      "/": () => setPalette(true),
    }),
    [],
  );
  useHotkeys(bindings);
  const orgName = session.org ? session.org.name : "";
  const copilotOwner = JSON.stringify([
    session.user.sub,
    session.org?.id,
    session.org?.role,
    session.user.ops,
  ]);
  const lang = useLocale() === "fa" ? "fa" : "en";
  const pathname = usePathname();
  const workspace = assistantWorkspace(copilotUrl, session.org?.id, lang);
  const connected = Boolean(agentEnabled && workspace);
  const prompts = connected
    ? suggestionsFor(pathname, lang)
    : lang === "fa"
      ? ["مراحل قابل مشاهده را توضیح بده", "بر اساس این صفحه چه چیزی نیاز به بررسی دارد؟"]
      : ["Explain the stages shown here", "What needs attention on this page?"];
  return (
    <SessionProvider value={session}>
      <a
        href="#main"
        className="rounded-control bg-surface sr-only z-50 px-4 py-2 focus:not-sr-only focus:fixed focus:start-3 focus:top-3"
      >
        {t("skip")}
      </a>
      <div
        data-expanded={expanded}
        className="resana-shell flex min-h-dvh lg:h-dvh lg:overflow-hidden"
      >
        <aside
          id="workspace-nav"
          className="text-chrome hidden w-[16.5rem] shrink-0 flex-col gap-4 overflow-y-auto px-3 pt-3 pb-3 lg:flex"
        >
          <Brand org={orgName} />
          <SidebarNav copilotUrl={workspace} />
          <p className="text-chrome-muted border-chrome-line mt-auto rounded-xl border bg-white/[0.04] px-3.5 py-3 text-xs">
            {t("poweredBy")}
          </p>
        </aside>
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="app-sheet flex min-h-dvh flex-1 flex-col lg:min-h-0 lg:overflow-y-auto lg:rounded-2xl">
            <header className="workspace-bar border-line bg-bg/85 sticky top-0 z-30 flex h-14 shrink-0 items-center gap-1.5 border-b px-2 backdrop-blur-md sm:px-6 lg:px-8">
              <Button
                variant="ghost"
                size="icon"
                className="rail-trigger hidden lg:inline-flex"
                aria-expanded={expanded}
                aria-controls="workspace-nav"
                aria-label={t("openMenu")}
                onClick={() => setExpanded(!expanded)}
              >
                <PanelLeft aria-hidden className="rtl:rotate-180" />
              </Button>
              <DialogPrimitive.Root open={drawer} onOpenChange={setDrawer}>
                <DialogPrimitive.Trigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="lg:hidden"
                    aria-label={t("openMenu")}
                  >
                    <MenuIcon aria-hidden />
                  </Button>
                </DialogPrimitive.Trigger>
                <DialogPrimitive.Portal>
                  <DialogPrimitive.Overlay className="bg-ink-950/50 animate-fade fixed inset-0 z-50 lg:hidden" />
                  <DialogPrimitive.Content
                    onEscapeKeyDown={(event) => {
                      const field = event.target;
                      if (
                        field instanceof HTMLInputElement &&
                        field.type === "search" &&
                        field.value
                      )
                        event.preventDefault();
                    }}
                    className="resana-drawer text-chrome shadow-glow animate-fade fixed inset-y-0 start-0 z-50 flex w-72 flex-col gap-4 overflow-y-auto px-3 py-4 lg:hidden"
                  >
                    <DialogPrimitive.Title className="sr-only">
                      {t("openMenu")}
                    </DialogPrimitive.Title>
                    <div className="flex items-center justify-between">
                      <Brand org={orgName} />
                      <DialogPrimitive.Close asChild>
                        <button
                          type="button"
                          aria-label={t("closeMenu")}
                          className="text-chrome-muted hover:bg-chrome-hover hover:text-chrome focus-visible:outline-chrome-accent grid size-8 place-items-center rounded-lg"
                        >
                          <X className="size-4" aria-hidden />
                        </button>
                      </DialogPrimitive.Close>
                    </div>
                    <SidebarNav onNavigate={() => setDrawer(false)} copilotUrl={workspace} />
                  </DialogPrimitive.Content>
                </DialogPrimitive.Portal>
              </DialogPrimitive.Root>
              <button
                type="button"
                aria-haspopup="dialog"
                onClick={() => setPalette(true)}
                aria-label={t("searchCompact")}
                className="border-line bg-surface text-muted hover:border-fg/30 focus-visible:outline-fg flex h-11 min-w-11 flex-1 items-center justify-center gap-2.5 rounded-xl border px-2 text-sm transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 sm:max-w-xl sm:justify-start sm:px-3.5"
              >
                <Search className="size-[1.125rem] shrink-0" strokeWidth={1.75} aria-hidden />
                <span className="hidden min-w-0 flex-1 truncate text-start sm:block">
                  {t("commandPlaceholder")}
                </span>
                <span className="ms-auto hidden items-center gap-1 sm:flex" dir="ltr">
                  <Kbd>Ctrl</Kbd>
                  <Kbd>K</Kbd>
                </span>
              </button>
              <WorkspaceAssistant lang={lang} href={workspace} />
              <div className="ms-auto flex shrink-0 items-center gap-1">
                <Notifications />
                <UserMenu />
              </div>
            </header>
            <CopilotStrip key={pathname} prompts={prompts} />
            <main
              id="main"
              className="motion-page mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-7"
            >
              {children}
            </main>
          </div>
        </div>
      </div>
      <CommandPalette
        open={palette}
        onOpenChange={setPalette}
        copilotUrl={connected ? workspace : null}
      />
      <CopilotDock
        product="ahanroba"
        key={copilotOwner}
        owner={copilotOwner}
        productName={lang === "fa" ? "آهن‌ربا" : "Ahanroba"}
        locale={lang}
        pathname={pathname}
        mode={connected ? "copilot" : "page"}
        suggestions={prompts}
        launcher="always"
        endpoint={connected ? "/api/copilot" : "/api/v1/ai"}
        fullHref={workspace}
      />
    </SessionProvider>
  );
}
