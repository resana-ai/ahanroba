import { useQueryClient } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";

import { SessionProvider, type ClientSession } from "./session-context";

function PrivateNotes() {
  const cache = useQueryClient();
  return (
    <>
      <button
        type="button"
        onClick={() => cache.setQueryData(["notes", "tal_one"], "private text")}
      >
        Save
      </button>
      <p>{cache.getQueryData<string>(["notes", "tal_one"]) ?? "No notes"}</p>
    </>
  );
}

describe("signed-in cache scope", () => {
  test.each(["user", "org", "role", "ops"])("a change of %s drops all previous results", (key) => {
    const session: ClientSession = {
      user: { sub: "u1", name: "A", name_en: "A", ops: false, email: "", title: "", orgs: [] },
      org: { id: "o1", name: "A", name_en: "A", role: "owner" },
    };
    const show = () => (
      <SessionProvider value={session}>
        <PrivateNotes />
      </SessionProvider>
    );
    const { rerender } = render(show());
    screen.getByRole("button").click();
    rerender(show());
    expect(screen.getByText("private text")).toBeTruthy();
    if (key === "user") session.user.sub = "u2";
    if (key === "ops") session.user.ops = true;
    if (key === "role" && session.org) session.org.role = "viewer";
    if (key === "org" && session.org) session.org.id = "o2";
    rerender(show());
    expect(screen.getByText("No notes")).toBeTruthy();
  });
});
