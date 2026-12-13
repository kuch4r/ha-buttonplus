// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import defaults from "../tests/fixtures/settings/default.json";
import "./bp-home-tab";
import type { BpHomeTab } from "./bp-home-tab";
import { STARTER_LAYOUTS } from "./home";
import type { Settings } from "./types";

const base = defaults as Settings;
const settings: Settings = {
  ...base,
  home: {
    widgets: [
      ...base.home!.widgets,
      {
        id: "temp",
        source: "entity",
        x: 0,
        y: 60,
        width: 50,
        fontsize: 3,
        align: "left",
        options: { entity: "sensor.t", unit: "°C", round: 1 },
      },
    ],
    indicators: [{ button: 5 }] as never[],
  },
};

async function mount(selected?: string) {
  const el = document.createElement("bp-home-tab") as BpHomeTab;
  el.settings = settings;
  el.selected = selected;
  el.entities = ["sensor.t", "weather.home"];
  const emitted: Settings[] = [];
  const selections: string[] = [];
  el.addEventListener("settings-changed", (e) =>
    emitted.push((e as CustomEvent).detail.settings),
  );
  el.addEventListener("widget-selected", (e) =>
    selections.push((e as CustomEvent).detail.id),
  );
  document.body.append(el);
  await el.updateComplete;
  const root = el.shadowRoot!;
  const field = <T extends HTMLElement = HTMLInputElement>(name: string) =>
    root.querySelector<T>(`[name="${name}"]`);
  const change = (name: string, value: string) => {
    const input = field<HTMLInputElement>(name)!;
    input.value = value;
    input.dispatchEvent(new Event("change"));
  };
  const temp = () =>
    emitted.at(-1)!.home!.widgets.find((w) => w.id === "temp")!;
  return { el, root, emitted, selections, field, change, temp };
}

afterEach(() => document.body.replaceChildren());

it("lists the widgets and selects one", async () => {
  const { root, selections, field } = await mount();
  const buttons = [
    ...root.querySelectorAll<HTMLButtonElement>("button.widget"),
  ];
  expect(
    buttons.map((b) => b.textContent!.replace(/\s+/g, " ").trim()),
  ).toEqual(["clock · Clock", "temp · Entity value · sensor.t"]);
  expect(field("x")).toBeNull();
  buttons[1].click();
  expect(selections).toEqual(["temp"]);
});

it("edits the selected widget's geometry as numbers", async () => {
  const { el, emitted, field, change, temp } = await mount("temp");
  expect(field("y")!.value).toBe("60");
  change("fontsize", "2");
  expect(temp()).toMatchObject({ fontsize: 2, y: 60 });
  change("x", "50");
  expect(temp().x).toBe(50);
  change("width", "");
  expect(temp().width).toBeNaN();
  change("y", "33");
  expect(temp().y).toBe(35);
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  change("y", "36");
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  expect(field("y")!.value).toBe("35");
  change("width", "2");
  expect(temp().width).toBe(5);
  change("width", "47");
  expect(temp().width).toBe(45);
  change("align", "right");
  expect(temp().align).toBe("right");
});

it("keeps a geometry field as typed when an unrelated update rerenders it", async () => {
  const { el, field } = await mount("temp");
  field("x")!.value = "2";
  el.entities = [...el.entities, "light.new"];
  await el.updateComplete;
  expect(field("x")!.value).toBe("2");
});

it("drops an unfinished edit when another widget is selected", async () => {
  const { el, field } = await mount("temp");
  const typed = field("width")!;
  typed.value = "70";
  el.selected = "clock";
  await el.updateComplete;
  expect(typed.isConnected).toBe(false);
  expect(field("width")!.value).toBe(String(settings.home!.widgets[0].width));
});

it("edits entity options; emptied options are removed", async () => {
  const { field, change, temp } = await mount("temp");
  expect(field("entity")!.getAttribute("list")).toBe("entities");
  change("entity", " sensor.outdoor ");
  expect(temp().options).toEqual({
    entity: "sensor.outdoor",
    unit: "°C",
    round: 1,
  });
  change("round", "");
  expect(temp().options).not.toHaveProperty("round");
  change("round", "2");
  expect(temp().options.round).toBe(2);
  change("unit", "");
  expect(temp().options).not.toHaveProperty("unit");
  change("label", "Kitchen");
  expect(temp().options.label).toBe("Kitchen");
});

it("shows the fields of each source", async () => {
  const { el, field, change, emitted } = await mount("clock");
  expect(field("format")).not.toBeNull();
  expect(field("entity")).toBeNull();
  change("format", "date");
  expect(emitted.at(-1)!.home!.widgets[0].options).toEqual({ format: "date" });
  change("source", "template");
  expect(emitted.at(-1)!.home!.widgets[0]).toMatchObject({
    source: "template",
    options: {},
  });
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  expect(field("template")).not.toBeNull();
  expect(field("format")).toBeNull();
});

it("suggests only weather entities for a weather widget", async () => {
  const { el, root, field, change, emitted } = await mount("clock");
  change("source", "weather");
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  expect(field("entity")!.getAttribute("list")).toBe("weather-entities");
  const options = [...root.querySelectorAll("#weather-entities option")].map(
    (o) => o.getAttribute("value"),
  );
  expect(options).toEqual(["weather.home"]);
});

it("switches a weather widget to the 12-hour forecast and back", async () => {
  const { el, field, change, emitted } = await mount("clock");
  change("source", "weather");
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  expect(field<HTMLSelectElement>("show")!.value).toBe("condition");
  change("show", "forecast");
  expect(
    emitted.at(-1)!.home!.widgets.find((w) => w.id === "clock")!.options,
  ).toEqual({ show: "forecast" });
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  expect(field<HTMLSelectElement>("show")!.value).toBe("forecast");
  change("show", "condition");
  expect(
    emitted.at(-1)!.home!.widgets.find((w) => w.id === "clock")!.options,
  ).toEqual({});
});

it("adds a widget in a free place and selects it", async () => {
  const { change, emitted, selections } = await mount();
  change("add", "weather");
  const added = emitted.at(-1)!.home!.widgets.at(-1)!;
  expect(added).toMatchObject({
    id: "weather",
    source: "weather",
    x: 50,
    y: 50,
  });
  expect(selections).toEqual(["weather"]);
});

it("removes the selected widget", async () => {
  const { root, emitted } = await mount("temp");
  root.querySelector<HTMLButtonElement>("button.remove")!.click();
  expect(emitted.at(-1)!.home!.widgets.map((w) => w.id)).toEqual(["clock"]);
});

it("replaces the widgets with a starter layout, keeping indicators", async () => {
  const { el, root, change, emitted, selections } = await mount();
  const use = root.querySelector<HTMLButtonElement>("button.use-starter")!;
  expect(use.disabled).toBe(true);
  change("starter", "clock_4_values");
  await el.updateComplete;
  expect(use.disabled).toBe(false);
  use.click();
  expect(emitted.at(-1)!.home).toEqual({
    widgets: STARTER_LAYOUTS[0].widgets,
    indicators: [{ button: 5 }],
  });
  expect(selections).toEqual(["clock"]);
});

it("disables every field while applying", async () => {
  const { el, root } = await mount("temp");
  el.disabled = true;
  await el.updateComplete;
  const fields = [
    ...root.querySelectorAll<HTMLInputElement>(
      "input, select, textarea, button.remove",
    ),
  ];
  expect(fields.length).toBeGreaterThan(5);
  expect(fields.every((f) => f.disabled)).toBe(true);
});
