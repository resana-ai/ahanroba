import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { PageHeader } from "./page-header";

vi.mock("@/components/shell/sidebar", () => ({
  RouteTile: () => <span data-testid="route-tile" />,
}));

test("renders the title as the single page heading with its description and actions", () => {
  render(
    <PageHeader
      eyebrow="Ahanroba"
      title="Talent bank"
      description="Everyone, with where their data came from"
      actions={<button type="button">Add manually</button>}
    />,
  );
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Talent bank");
  expect(screen.getByText("Everyone, with where their data came from")).toBeTruthy();
  expect(screen.getByText("Ahanroba")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Add manually" })).toBeTruthy();
});

test("omits optional parts when they are not given", () => {
  const { container } = render(<PageHeader title="Tasks" />);
  expect(container.querySelectorAll("p")).toHaveLength(0);
  expect(screen.queryByRole("button")).toBeNull();
});

test("puts the page's own icon beside its title", () => {
  render(<PageHeader title="Sara Ahmadi" />);
  expect(screen.getByTestId("route-tile")).toBeTruthy();
});
