import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { expect, test } from "vitest";

import CampaignAccess from "@/app/[locale]/(app)/campaigns/layout";
import { SessionProvider } from "@/components/shell/session-context";
import en from "@/messages/en";
import fa from "@/messages/fa";

test.each(["en", "fa"])("unmounts restricted campaigns after role changes in %s", (locale) => {
  const messages = locale === "en" ? en : fa;
  const panel = (role: string | null) => (
    <NextIntlClientProvider locale={locale} messages={messages}>
      <SessionProvider
        value={{
          user: {
            sub: "usr_a",
            name: "Viewer",
            name_en: "Viewer",
            email: "",
            title: "",
            orgs: [],
            ops: false,
          },
          org: role ? { id: "org_test", name: "Employer", name_en: "Employer", role } : null,
        }}
      >
        <CampaignAccess>
          <span>Restricted campaign editor</span>
        </CampaignAccess>
      </SessionProvider>
    </NextIntlClientProvider>
  );
  const { rerender } = render(panel("recruiter"));
  for (const role of ["recruiter", "owner", "admin"]) {
    rerender(panel(role));
    expect(screen.getByText("Restricted campaign editor")).toBeTruthy();
  }
  for (const role of ["viewer", "hiring_manager", "custom", null]) {
    rerender(panel(role));
    expect(screen.queryByText("Restricted campaign editor")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe(messages.campaigns.needAccess);
  }
});
