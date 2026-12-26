import { render, renderHook } from "@testing-library/react";
import { describe, expect, test } from "vitest";

import { useHotkeys } from "./hotkeys";

/** A real handler that counts how often the hook ran it. */
const counter = () => {
  const handler = Object.assign(
    () => {
      handler.calls += 1;
    },
    { calls: 0 },
  );
  return handler;
};

const press = (target: EventTarget, key: string, modifiers: KeyboardEventInit = {}) => {
  const event = new KeyboardEvent("keydown", {
    key,
    bubbles: true,
    cancelable: true,
    ...modifiers,
  });
  target.dispatchEvent(event);
  return event;
};

describe("useHotkeys", () => {
  test("runs the bound action and prevents the browser default", () => {
    const search = counter();
    renderHook(() => useHotkeys({ "/": search }));
    const event = press(window, "/");
    expect(search.calls).toBe(1);
    expect(event.defaultPrevented).toBe(true);
  });

  test("treats Ctrl and Cmd alike and ignores case", () => {
    const palette = counter();
    renderHook(() => useHotkeys({ "mod+k": palette }));
    press(window, "K", { ctrlKey: true });
    press(window, "k", { metaKey: true });
    expect(palette.calls).toBe(2);
  });

  test("plain keys do nothing while typing but modifier combos still work", () => {
    const search = counter();
    const palette = counter();
    const { getByRole } = render(<input aria-label="name" />);
    renderHook(() => useHotkeys({ "/": search, "mod+k": palette }));
    const input = getByRole("textbox");
    const typed = press(input, "/");
    press(input, "k", { ctrlKey: true });
    expect(search.calls).toBe(0);
    expect(typed.defaultPrevented).toBe(false);
    expect(palette.calls).toBe(1);
  });

  test("unbound keys pass through", () => {
    const search = counter();
    renderHook(() => useHotkeys({ "/": search }));
    expect(press(window, "x").defaultPrevented).toBe(false);
  });

  test("Enter keeps the focused person's link and paging button in control", () => {
    const openRow = counter();
    const { getByRole } = render(
      <>
        <button type="button">Load more</button>
        <a href="#second">Second person</a>
      </>,
    );
    renderHook(() => useHotkeys({ enter: openRow }));
    for (const role of ["button", "link"]) {
      expect(press(getByRole(role), "Enter").defaultPrevented).toBe(false);
    }
    expect(openRow.calls).toBe(0);
    press(window, "Enter");
    expect(openRow.calls).toBe(1);
  });

  test("row shortcuts stay out of popups and composition sessions", () => {
    const choose = counter();
    const { getByRole } = render(
      <div role="dialog">
        <span data-focusable>Confirm</span>
      </div>,
    );
    renderHook(() => useHotkeys({ x: choose }));
    const child = getByRole("dialog").querySelector("[data-focusable]");
    if (!child) throw new Error("Missing control");
    press(child, "x");
    press(window, "x", { isComposing: true });
    press(window, "x", { altKey: true });
    expect(choose.calls).toBe(0);
  });

  test("disabled bindings and unmounted hooks stop listening", () => {
    const search = counter();
    const { rerender, unmount } = renderHook(({ on }) => useHotkeys({ "/": search }, on), {
      initialProps: { on: false },
    });
    press(window, "/");
    rerender({ on: true });
    press(window, "/");
    unmount();
    press(window, "/");
    expect(search.calls).toBe(1);
  });
});
