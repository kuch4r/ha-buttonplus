import { describe, expect, it } from "vitest";
import defaultFixture from "../tests/fixtures/settings/default.json";
import {
  addPage,
  assignThermostatButton,
  movePage,
  newPageId,
  pageNumber,
  patchPageConfig,
  removePage,
} from "./pages";
import type { Settings } from "./types";

const base = (): Settings => structuredClone(defaultFixture) as Settings;

describe("feature page management", () => {
  it("adds Thermostat and Weather pages and allows duplicates with unique IDs", () => {
    let s = addPage(base(), "thermostat");
    s = addPage(s, "thermostat");
    s = addPage(s, "weather");
    expect(s.pages?.map((p) => [p.id, p.type])).toEqual([
      ["thermostat", "thermostat"],
      ["thermostat_2", "thermostat"],
      ["weather", "weather"],
    ]);
    expect(newPageId(s.pages!, "thermostat")).toBe("thermostat_3");
    expect(pageNumber(s, "home")).toBe(1);
    expect(pageNumber(s, "thermostat")).toBe(2);
    expect(pageNumber(s, "thermostat_2")).toBe(3);
    expect(pageNumber(s, "weather")).toBe(4);
  });

  it("reorders and removes pages", () => {
    let s = addPage(addPage(base(), "thermostat"), "weather");
    s = movePage(s, "weather", -1);
    expect(s.pages?.map((p) => p.id)).toEqual(["weather", "thermostat"]);
    expect(pageNumber(s, "weather")).toBe(2);
    s = removePage(s, "weather");
    expect(s.pages?.map((p) => p.id)).toEqual(["thermostat"]);
  });

  it("remaps Home page shortcuts when pages are reordered or removed", () => {
    let s = addPage(addPage(base(), "thermostat"), "weather");
    s = {
      ...s,
      home: {
        ...s.home!,
        indicators: [
          {
            button: 5,
            condition: { kind: "on", entity: "" },
            color: "#ffffff",
            sides: ["front"],
            off_color: null,
            label: "Thermostat",
            label_entity: "",
            label_attribute: "",
            action: { kind: "page", page: 2 },
          },
          {
            button: 6,
            condition: { kind: "on", entity: "" },
            color: "#ffffff",
            sides: ["front"],
            off_color: null,
            label: "Weather",
            label_entity: "",
            label_attribute: "",
            action: { kind: "page", page: 3 },
          },
        ],
      },
    };
    s = movePage(s, "weather", -1);
    expect(s.home!.indicators.map((i) => i.action)).toEqual([
      { kind: "page", page: 3 },
      { kind: "page", page: 2 },
    ]);
    s = removePage(s, "weather");
    expect(s.home!.indicators.map((i) => i.action)).toEqual([{ kind: "page", page: 2 }, { kind: "none" }]);
  });

  it("patches config and deduplicates thermostat button assignments", () => {
    let s = addPage(base(), "thermostat");
    s = patchPageConfig(s, "thermostat", { entity: "climate.living", step: 1 });
    s = assignThermostatButton(s, "thermostat", "up", 5);
    s = assignThermostatButton(s, "thermostat", "down", 5);
    const page = s.pages![0];
    expect(page.type).toBe("thermostat");
    if (page.type === "thermostat") {
      expect(page.config.entity).toBe("climate.living");
      expect(page.config.step).toBe(1);
      expect(page.config.buttons.up).toBeNull();
      expect(page.config.buttons.down).toBe(5);
    }
  });
});
