import { expect, it } from "vitest";
import defaults from "../tests/fixtures/settings/default.json";
import {
  STARTER_LAYOUTS,
  addWidget,
  freeSpot,
  patchWidget,
  removeWidget,
  uniqueId,
  withOption,
  withSource,
  withStarter,
} from "./home";
import { overlapping, overflows } from "./home-geometry";
import type { Settings } from "./types";

const settings = defaults as Settings;
const widgets = (s: Settings) => s.home!.widgets;

it("adds a widget below the clock with a unique id", () => {
  const first = addWidget(settings, "entity");
  expect(first.id).toBe("entity");
  expect(widgets(first.settings).at(-1)).toEqual({
    id: "entity",
    source: "entity",
    x: 0,
    y: 50,
    width: 50,
    fontsize: 2,
    align: "center",
    options: {},
  });
  const second = addWidget(first.settings, "entity");
  expect(second.id).toBe("entity_2");
  expect(widgets(second.settings).at(-1)).toMatchObject({ x: 50, y: 50 });
  expect(widgets(second.settings).at(0)).toEqual(widgets(settings)[0]);
});

it("places a widget at the top left when the screen is full", () => {
  const full = patchWidget(settings, "clock", { fontsize: 10 });
  expect(freeSpot(widgets(full), 50, 2)).toBeUndefined();
  expect(widgets(addWidget(full, "clock").settings).at(-1)).toMatchObject({ id: "clock_2", x: 0, y: 0 });
});

it("numbers ids past the ones taken", () => {
  expect(uniqueId("clock", [])).toBe("clock");
  expect(uniqueId("clock", ["clock", "clock_2"])).toBe("clock_3");
});

it("sets an option and removes it when emptied", () => {
  const set = withOption(settings, "clock", "format", "date");
  expect(widgets(set)[0].options).toEqual({ format: "date" });
  expect(widgets(withOption(set, "clock", "format", "")).at(0)!.options).toEqual({});
  expect(widgets(withOption(set, "clock", "format", undefined)).at(0)!.options).toEqual({});
});

it("keeps only the label when the source changes", () => {
  const entity = withOption(withOption(settings, "clock", "label", "Now"), "clock", "format", "date");
  const changed = withSource(entity, "clock", "entity");
  expect(widgets(changed)[0]).toMatchObject({ source: "entity", options: { label: "Now" }, width: 100 });
});

it("removes a widget and keeps the rest of the settings", () => {
  const removed = removeWidget(settings, "clock");
  expect(widgets(removed)).toEqual([]);
  expect(removed.general).toBe(settings.general);
});

it("replaces the widgets with a starter layout and keeps the indicators", () => {
  const indicators = [{ button: 5 }] as never[];
  const s = { ...settings, home: { ...settings.home!, indicators } };
  const layout = STARTER_LAYOUTS[0];
  const result = withStarter(s, layout);
  expect(widgets(result)).toEqual(layout.widgets);
  expect(widgets(result)).not.toBe(layout.widgets);
  expect(result.home!.indicators).toBe(indicators);
});

it.each(STARTER_LAYOUTS.map((l) => [l.name, l] as const))("starter layout %s fits without overlaps", (_, layout) => {
  expect(overlapping(layout.widgets).size).toBe(0);
  expect(layout.widgets.filter(overflows)).toEqual([]);
});
