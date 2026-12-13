// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import { loadEntityPicker } from "./ha-elements";

afterEach(() => {
  delete (window as unknown as { loadCardHelpers?: unknown }).loadCardHelpers;
});

it("gives up after the timeout when HA's card helpers never load", async () => {
  (window as unknown as { loadCardHelpers: () => Promise<never> }).loadCardHelpers = () => new Promise(() => {});
  expect(await loadEntityPicker(10)).toBe(false);
});

it("falls back when HA's card helpers are missing", async () => {
  expect(await loadEntityPicker(10)).toBe(false);
});
