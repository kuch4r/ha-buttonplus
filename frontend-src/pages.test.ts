import { describe, expect, it } from "vitest";
import defaultFixture from "../tests/fixtures/settings/default.json";
import {
  addPage,
  assignThermostatButton,
  defaultLightButton,
  movePage,
  newPageId,
  pageNumber,
  patchPageConfig,
  previewPageNumber,
  removeLightButton,
  removePage,
  setLightButton,
} from "./pages";
import type { PageModel, Settings } from "./types";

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

  it("resolves preview page numbers from the saved model slots", () => {
    const model: PageModel = {
      connectors: [],
      buttons: [],
      items: [
        { displayitemid: "0", slot: "home/clock", page: 1, x: 0, y: 0, width: 100, fontsize: 16, label: "", unit: "", value: "12:00" },
        { displayitemid: "1", slot: "thermostat/target", page: 2, x: 0, y: 0, width: 100, fontsize: 16, label: "", unit: "", value: "21" },
        { displayitemid: "2", slot: "weather/current", page: 3, x: 0, y: 0, width: 100, fontsize: 16, label: "", unit: "", value: "15" },
      ],
    };
    expect(previewPageNumber(model, "home")).toBe(1);
    expect(previewPageNumber(model, "weather")).toBe(3);
    expect(previewPageNumber(model, "thermostat_2")).toBe(-1);

    // Display-less device (no screen items) falls back to button page numbers
    const s = addPage(base(), "lights");
    const barModel: PageModel = {
      connectors: [1],
      items: [],
      buttons: [{ buttonid: "5-2", position: 5, page: 2, label: "Relax", toplabel: "", svg: "" }],
    };
    expect(previewPageNumber(barModel, "lights", s)).toBe(2);
  });

  it("adds Lights pages and manages light button assignments", () => {
    let s = addPage(base(), "lights");
    s = patchPageConfig(s, "lights", { dim_entity: "light.room", dim_step: 15 });
    s = setLightButton(s, "lights", {
      ...defaultLightButton(6, "scenes"),
      scenes: ["scene.relax", "scene.bright"],
    });
    s = setLightButton(s, "lights", { ...defaultLightButton(5, "light"), entity: "light.island" });
    const page = s.pages![0];
    expect(page.type).toBe("lights");
    if (page.type === "lights") {
      expect(page.config.dim_entity).toBe("light.room");
      expect(page.config.dim_step).toBe(15);
      expect(page.config.buttons.map((b) => [b.button, b.kind])).toEqual([
        [5, "light"],
        [6, "scenes"],
      ]);
    }
    s = removeLightButton(s, "lights", 5);
    const after = s.pages![0];
    expect(after.type === "lights" && after.config.buttons.map((b) => b.button)).toEqual([6]);
  });
});
