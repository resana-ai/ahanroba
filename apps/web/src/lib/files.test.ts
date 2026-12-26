import { createTranslator } from "next-intl";
import { describe, expect, test } from "vitest";

import en from "@/messages/en";
import fa from "@/messages/fa";

import { fileSize, sha256Hex, splitList } from "./files";

const english = createTranslator({ locale: "en", messages: en, timeZone: "Asia/Tehran" });
const persian = createTranslator({ locale: "fa", messages: fa, timeZone: "Asia/Tehran" });

describe("fileSize", () => {
  test.each([
    [900, "900 B"],
    [1536, "1.5 KB"],
    [5 * 1024 ** 2, "5 MB"],
    [3 * 1024 ** 4, "3,072 GB"],
  ])("%d bytes in English", (bytes, expected) => {
    expect(english("imports.fileSize", fileSize(bytes, "en"))).toBe(expected);
  });

  test.each([
    [0, "۰ بایت"],
    [1536, "۱٫۵ کیلوبایت"],
    [2 * 1024 ** 3, "۲ گیگابایت"],
  ])("%d bytes in Persian digits and units", (bytes, expected) => {
    expect(persian("imports.fileSize", fileSize(bytes, "fa"))).toBe(expected);
  });

  test("defaults to English", () => {
    expect(fileSize(2048)).toEqual({ value: "2", unit: "kilobyte" });
  });
});

describe("splitList", () => {
  test("splits on Latin and Persian commas, semicolons and new lines", () => {
    expect(splitList("Python، Go, Kubernetes;  SQL\n\n Django ")).toEqual([
      "Python",
      "Go",
      "Kubernetes",
      "SQL",
      "Django",
    ]);
  });

  test("returns nothing for blank input", () => {
    expect(splitList(" ,، ; ")).toEqual([]);
  });
});

describe("sha256Hex", () => {
  test("matches the published digest of abc", async () => {
    expect(await sha256Hex(new Blob(["abc"]))).toBe(
      "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
    );
  });

  test("hashes UTF-8 Persian text byte for byte", async () => {
    const text = "آهنربا";
    const expected = Array.from(
      new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))),
      (b) => b.toString(16).padStart(2, "0"),
    ).join("");
    expect(await sha256Hex(new Blob([text]))).toBe(expected);
  });
});
