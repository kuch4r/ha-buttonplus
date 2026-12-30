import { expect, it } from "vitest";
import {
  actionOfKind,
  addIndicator,
  buttonSummary,
  conditionOfKind,
  indicatorOn,
  navPositions,
  patchIndicator,
  removeIndicator,
  withSide,
} from "./indicators";
import type { Settings } from "./types";

const settings = {
  general: {},
  home: { widgets: [{ id: "clock" }], indicators: [] },
} as unknown as Settings;

it("finds the navigation buttons as the backend does", () => {
  const free = { previous: null, next: null };
  expect(navPositions([0, 3, 1, 1], free)).toEqual([3, 4]);
  expect(navPositions([0, 3, 1, 1], { previous: 7, next: 8 })).toEqual([7, 8]);
  expect(navPositions([0, 3, 1, 0], { previous: 7, next: 8 })).toEqual([3, 4]);
  expect(navPositions([1, 1, 0, 0], free)).toEqual([]);
});

it("adds, patches and removes one button's indicator, keeping the widgets", () => {
  const added = addIndicator(settings, 5);
  expect(indicatorOn(added, 5)).toMatchObject({
    button: 5,
    condition: { kind: "on", entity: "" },
    color: "#FF8000",
    sides: ["front", "wall"],
    off_color: null,
    action: { kind: "none" },
  });
  expect(added.home!.widgets).toBe(settings.home!.widgets);
  const two = addIndicator(added, 6);
  const patched = patchIndicator(two, 6, { label: "Heat" });
  expect(indicatorOn(patched, 6)!.label).toBe("Heat");
  expect(indicatorOn(patched, 5)).toBe(indicatorOn(two, 5));
  expect(removeIndicator(patched, 5).home!.indicators.map((i) => i.button)).toEqual([6]);
  expect(settings.home!.indicators).toEqual([]);
});

it("changes the condition kind, keeping the entity and a value of the right type", () => {
  const on = { kind: "on" as const, entity: "climate.x", attribute: "hvac_action" };
  expect(conditionOfKind(on, "equals")).toEqual({ ...on, kind: "equals", value: "" });
  expect(conditionOfKind({ ...on, kind: "equals", value: "heating" }, "equals").value).toBe("heating");
  expect(conditionOfKind({ ...on, kind: "equals", value: "heating" }, "above").value).toBeNaN();
  expect(conditionOfKind({ ...on, kind: "below", value: 3 }, "above").value).toBe(3);
  expect(conditionOfKind({ ...on, kind: "equals", value: "x" }, "on")).toEqual(on);
  expect(conditionOfKind(on, "template")).toEqual({ kind: "template", template: "" });
});

it("starts each press action with its own fields", () => {
  expect(actionOfKind("none")).toEqual({ kind: "none" });
  expect(actionOfKind("toggle")).toEqual({ kind: "toggle", entity: "" });
  expect(actionOfKind("run")).toEqual({ kind: "run", entity: "" });
  expect(actionOfKind("page")).toEqual({ kind: "page", page: 1 });
});

it("keeps at least one LED side", () => {
  expect(withSide(["front", "wall"], "front", false)).toEqual(["wall"]);
  expect(withSide(["wall"], "wall", false)).toEqual(["wall"]);
  expect(withSide(["wall"], "front", true)).toEqual(["front", "wall"]);
});

it("supports action-only buttons and summarises status, action, or both", () => {
  const actionOnly = addIndicator(settings, 6, { withStatus: false });
  const btn = indicatorOn(actionOnly, 6)!;
  expect(btn.condition).toBeNull();
  expect(buttonSummary(btn)).toBe("button");
  expect(buttonSummary({ ...btn, action: { kind: "run", entity: "script.night" } })).toBe("script.night");
  expect(buttonSummary({ ...btn, action: { kind: "page", page: 2 } })).toBe("page 2");
  expect(
    buttonSummary({
      ...btn,
      condition: { kind: "on", entity: "climate.living" },
      action: { kind: "page", page: 2 },
    }),
  ).toBe("climate.living / page 2");
});
