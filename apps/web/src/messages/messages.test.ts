import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { createTranslator, IntlErrorCode } from "next-intl";
import { describe, expect, test } from "vitest";

import en from "./en";
import fa from "./fa";

type Tree = { [key: string]: string | Tree };

const root = dirname(fileURLToPath(import.meta.url));
const dir = (locale: string) => join(root, locale);

function files(locale: string): Record<string, Tree> {
  return Object.fromEntries(
    readdirSync(dir(locale))
      .filter((name) => name.endsWith(".json"))
      .map((name) => [name, JSON.parse(readFileSync(join(dir(locale), name), "utf-8")) as Tree]),
  );
}

function leaves(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string" ? [prefix + key] : leaves(value, `${prefix}${key}.`),
  );
}

describe("message catalogues", () => {
  test("English and Persian define exactly the same keys in every file", () => {
    const enFiles = files("en");
    const faFiles = files("fa");
    expect(Object.keys(faFiles).sort()).toEqual(Object.keys(enFiles).sort());
    for (const [name, tree] of Object.entries(enFiles)) {
      expect(leaves(faFiles[name] ?? {}).sort(), name).toEqual(leaves(tree).sort());
    }
  });

  test("no two files claim the same top-level namespace", () => {
    for (const locale of ["en", "fa"]) {
      const seen = new Map<string, string>();
      for (const [name, tree] of Object.entries(files(locale))) {
        for (const namespace of Object.keys(tree)) {
          expect(seen.get(namespace), `${locale}/${name} redefines ${namespace}`).toBeUndefined();
          seen.set(namespace, name);
        }
      }
    }
  });

  test.each([
    ["en", en],
    ["fa", fa],
  ] as const)("every %s message is valid ICU", (locale, messages) => {
    const invalid: string[] = [];
    const t = createTranslator({
      locale,
      messages,
      timeZone: "Asia/Tehran",
      onError: (error) => {
        if (error.code === IntlErrorCode.INVALID_MESSAGE) invalid.push(error.message);
      },
    });
    for (const key of leaves(messages as Tree)) {
      t(key as never);
    }
    expect(invalid).toEqual([]);
  });
});

describe("numbers inside sentences follow the locale", () => {
  const fat = createTranslator({ locale: "fa", messages: fa, timeZone: "Asia/Tehran" });
  const ent = createTranslator({ locale: "en", messages: en, timeZone: "Asia/Tehran" });

  test.each([
    ["campaigns.stats.step", { n: 1 }, "قدم ۱", "Step 1"],
    ["inbox.ourStep", { n: 2 }, "پیام ما · قدم ۲", "Our message · step 2"],
    ["approvals.stepLine", { n: 3, days: 4 }, "قدم ۳ · پس از ۴ روز", "Step 3 · after 4 days"],
    ["missions.shortlistOf", { count: 12, target: 25 }, "۱۲ از ۲۵ نفر", "12 of 25 people"],
    ["imports.percent", { value: 40 }, "۴۰٪", "40%"],
    ["pools.added", { count: 3 }, "۳ نفر اضافه شد", null],
    ["settings.senders.warmup", { stage: 2 }, "گرم‌کردن صندوق — مرحله‌ی ۲", null],
  ] as const)("%s", (key, values, persian, english) => {
    expect(fat(key as never, values as never)).toBe(persian);
    if (english) expect(ent(key as never, values as never)).toBe(english);
    expect(fat(key as never, values as never)).not.toMatch(/[0-9]/);
  });

  test("large counts are grouped with the separator of the locale", () => {
    expect(ent("approvals.sender" as never, { name: "Sara", cap: 1500 } as never)).toBe(
      "Sender: Sara · daily cap 1,500",
    );
    expect(fat("approvals.sender" as never, { name: "سارا", cap: 1500 } as never)).toBe(
      "فرستنده: سارا · سقف روزانه ۱٬۵۰۰",
    );
  });
});

describe("punctuation follows the locale", () => {
  test("quotations use curly quotes in English and guillemets in Persian", () => {
    const ent = createTranslator({ locale: "en", messages: en, namespace: "common" });
    const fat = createTranslator({ locale: "fa", messages: fa, namespace: "common" });
    expect(ent("quoted", { text: "Ready to send" })).toBe("“Ready to send”");
    expect(fat("quoted", { text: "آماده‌ی ارسال" })).toBe("«آماده‌ی ارسال»");
  });
});
