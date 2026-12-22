"use client";

import { Button } from "@resana/ui/button";
import { Dialog, DialogContent, DialogFooter } from "@resana/ui/dialog";
import { cn } from "@resana/ui/cn";
import { Avatar } from "@resana/ui/feedback";
import {
  Menu,
  MenuContent,
  MenuItem,
  MenuLabel,
  MenuSeparator,
  MenuTrigger,
} from "@resana/ui/menu";
import { useQueryClient } from "@tanstack/react-query";
import { Building2, Check, Languages, LogOut, Monitor, Moon, Sun } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { usePathname, useRouter } from "@/i18n/navigation";

import { useTheme } from "../providers/theme";
import { useSession } from "./session-context";
import { switchOrganization } from "./switch-organization";

export function UserMenu() {
  const t = useTranslations("shell");
  const { user, org } = useSession();
  const { choice, setChoice } = useTheme();
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  function switchLanguage() {
    const next = locale === "fa" ? "en" : "fa";
    const target = new URL(window.location.href);
    if (target.hash) {
      // A client-side redirect from the default locale prefix loses the
      // current fragment. The browser keeps it across the HTTP redirect.
      target.pathname = "/" + next + pathname;
      window.location.replace(target.href);
      return;
    }
    router.replace(pathname + target.search, { locale: next });
  }
  const client = useQueryClient();
  const common = useTranslations("common");
  const trigger = useRef<HTMLButtonElement>(null);
  const openingConfirmation = useRef(false);
  const [target, setTarget] = useState<string | null>(null);
  const [switching, setSwitching] = useState(false);
  const [failed, setFailed] = useState(false);
  const destination = user.orgs.find((item) => item.id === target && item.id !== org?.id);
  const confirmSwitch = async () => {
    if (!destination || switching) return;
    setFailed(false);
    setSwitching(true);
    const home = await switchOrganization(destination.id, locale);
    if (!home) {
      setFailed(true);
      setSwitching(false);
      return;
    }
    client.clear();
    // Start with a fresh document so the old organization's route cache is not reused.
    window.location.replace(home);
  };
  const displayName = locale === "fa" ? user.name : user.name_en || user.name;
  return (
    <Dialog
      open={Boolean(destination)}
      onOpenChange={(open) => {
        if (!open && !switching) setTarget(null);
      }}
    >
      <Menu>
        <MenuTrigger
          ref={trigger}
          className="flex items-center gap-2 rounded-full p-0.5 outline-offset-2 transition hover:opacity-90"
          aria-label={displayName}
        >
          <Avatar name={displayName} size={34} />
        </MenuTrigger>
        <MenuContent
          className="w-72"
          onCloseAutoFocus={(event) => {
            if (openingConfirmation.current) event.preventDefault();
            openingConfirmation.current = false;
          }}
        >
          <div className="flex items-center gap-3 px-3 py-2">
            <Avatar name={displayName} size={40} />
            <div className="flex min-w-0 flex-col">
              <span className="truncate text-sm font-bold">{displayName}</span>
              <span className="text-muted truncate text-xs">{user.email}</span>
              {org ? <span className="text-accent text-xs">{t(`role.${org.role}`)}</span> : null}
            </div>
          </div>
          <MenuSeparator />
          {user.orgs.length > 1 ? (
            <>
              <MenuLabel>{t("switchOrg")}</MenuLabel>
              {user.orgs.map((o) => (
                <MenuItem
                  key={o.id}
                  disabled={o.id === org?.id}
                  onSelect={() => {
                    openingConfirmation.current = true;
                    setFailed(false);
                    setTarget(o.id);
                  }}
                >
                  <Building2 aria-hidden />
                  <span className="flex-1">{locale === "fa" ? o.name : o.name_en || o.name}</span>
                  {o.id === org?.id ? <Check aria-hidden /> : null}
                </MenuItem>
              ))}
              <MenuSeparator />
            </>
          ) : null}
          <MenuLabel>{t("theme")}</MenuLabel>
          {(
            [
              ["light", Sun, t("themeLight")],
              ["dark", Moon, t("themeDark")],
              ["system", Monitor, t("themeSystem")],
            ] as const
          ).map(([value, Icon, label]) => (
            <MenuItem key={value} onSelect={() => setChoice(value)}>
              <Icon aria-hidden />
              <span className="flex-1">{label}</span>
              {choice === value ? <Check aria-hidden /> : null}
            </MenuItem>
          ))}
          <MenuSeparator />
          <MenuItem onSelect={switchLanguage}>
            <Languages aria-hidden />
            <span className="flex-1">{t("language")}</span>
            <span className={cn("text-muted text-xs", locale === "fa" && "latin")}>
              {t("otherLanguage")}
            </span>
          </MenuItem>
          <MenuSeparator />
          <form action="/bff/auth/logout" method="post">
            <MenuItem asChild>
              <button type="submit" className="w-full">
                <LogOut aria-hidden />
                {t("signOut")}
              </button>
            </MenuItem>
          </form>
        </MenuContent>
      </Menu>
      <DialogContent
        title={t("switchOrg")}
        description={
          destination
            ? t("switchOrgWarning", {
                name: locale === "fa" ? destination.name : destination.name_en || destination.name,
              })
            : undefined
        }
        closeLabel={common("close")}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          trigger.current?.focus();
        }}
      >
        {failed ? (
          <p role="alert" className="text-danger px-5 pt-4 text-sm">
            {t("switchOrgFailed")}
          </p>
        ) : null}
        <DialogFooter>
          <Button variant="ghost" disabled={switching} onClick={() => setTarget(null)}>
            {common("cancel")}
          </Button>
          <Button variant="primary" disabled={switching} onClick={confirmSwitch}>
            {switching ? common("loading") : t("switchOrg")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
