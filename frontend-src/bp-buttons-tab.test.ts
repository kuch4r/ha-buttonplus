// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import "./bp-buttons-tab";
import type { BpButtonsTab } from "./bp-buttons-tab";
import type { HomeAssistant, Indicator, Settings } from "./types";

const heating: Indicator = {
  button: 5,
  condition: { kind: "equals", entity: "climate.living", attribute: "hvac_action", value: "heating" },
  color: "#FF8000",
  sides: ["front", "wall"],
  off_color: null,
  label: "Heat",
  label_entity: "",
  label_attribute: "",
  action: { kind: "none" },
};

const settings = {
  general: {},
  home: { widgets: [], indicators: [heating] },
} as unknown as Settings;

async function mount(selected?: number) {
  const el = document.createElement("bp-buttons-tab") as BpButtonsTab;
  el.settings = settings;
  el.buttons = [3, 4, 5, 6, 7, 8];
  el.navigation = [3, 4];
  el.selected = selected;
  el.entities = ["climate.living", "script.night", "scene.movie", "light.lamp"];
  el.hass = {
    states: { "sensor.t": { state: "21", attributes: { battery: 80, friendly_name: "T" } } },
  } as unknown as HomeAssistant;
  const emitted: Settings[] = [];
  const selections: number[] = [];
  el.addEventListener("settings-changed", (e) => emitted.push((e as CustomEvent).detail.settings));
  el.addEventListener("button-selected", (e) => selections.push((e as CustomEvent).detail.position));
  document.body.append(el);
  await el.updateComplete;
  const root = el.shadowRoot!;
  const field = <T extends HTMLElement = HTMLInputElement>(name: string) => root.querySelector<T>(`[name="${name}"]`);
  const change = async (name: string, value: string | boolean) => {
    const input = field<HTMLInputElement>(name)!;
    if (typeof value === "boolean") input.checked = value;
    else input.value = value;
    input.dispatchEvent(new Event("change"));
    el.settings = emitted.at(-1)!;
    await el.updateComplete;
  };
  const shown = () => emitted.at(-1)!.home!.indicators.find((i) => i.button === 5)!;
  return { el, root, emitted, selections, field, change, shown };
}

afterEach(() => document.body.replaceChildren());

it("lists the buttons with what they do and selects one", async () => {
  const { root, selections } = await mount();
  const buttons = [...root.querySelectorAll<HTMLButtonElement>("button.button")];
  expect(buttons.map((b) => b.textContent!.replace(/\s+/g, " ").trim())).toEqual([
    "3 · navigation",
    "4 · navigation",
    "5 · climate.living",
    "6 · free",
    "7 · free",
    "8 · free",
  ]);
  buttons[3].click();
  expect(selections).toEqual([6]);
  expect(root.querySelector(".inspector")).toBeNull();
});

it("explains a navigation button instead of offering an indicator", async () => {
  const { root } = await mount(3);
  expect(root.querySelector(".inspector .note")?.textContent).toMatch(/pages back or forward/);
  expect(root.querySelector("button.add")).toBeNull();
});

it("keeps an indicator removable when its button is gone or pages", async () => {
  const { el, root, emitted } = await mount(9);
  el.settings = {
    ...settings,
    home: {
      widgets: [],
      indicators: [
        { ...heating, button: 9 },
        { ...heating, button: 3 },
      ],
    },
  };
  await el.updateComplete;
  const labels = [...root.querySelectorAll("button.button")].map((b) => b.textContent!.replace(/\s+/g, " ").trim());
  expect(labels.at(0)).toBe("3 · navigation");
  expect(labels.at(-1)).toBe("9 · not on the device");
  expect(root.querySelector(".inspector .note")?.textContent).toMatch(/not on the device/);
  root.querySelector<HTMLButtonElement>("button.remove")!.click();
  expect(emitted.at(-1)!.home!.indicators.map((i) => i.button)).toEqual([3]);
  el.selected = 3;
  await el.updateComplete;
  expect(root.querySelector(".inspector .note")?.textContent).toMatch(/pages back or forward: remove/);
  root.querySelector<HTMLButtonElement>("button.remove")!.click();
  expect(emitted.at(-1)!.home!.indicators.map((i) => i.button)).toEqual([9]);
});

it("adds an indicator to a free button", async () => {
  const { root, emitted } = await mount(6);
  root.querySelector<HTMLButtonElement>("button.add")!.click();
  expect(emitted.at(-1)!.home!.indicators.map((i) => i.button)).toEqual([5, 6]);
});

it("edits the condition; a new kind keeps the entity", async () => {
  const { field, change, shown } = await mount(5);
  expect(field("value")!.value).toBe("heating");
  await change("value", "idle");
  expect(shown().condition!.value).toBe("idle");
  await change("kind", "above");
  expect(shown().condition).toMatchObject({ kind: "above", entity: "climate.living", attribute: "hvac_action" });
  expect(field("value")!.type).toBe("number");
  await change("value", "21.5");
  expect(shown().condition!.value).toBe(21.5);
  await change("entity", " sensor.co2 ");
  expect(shown().condition!.entity).toBe("sensor.co2");
  await change("kind", "template");
  expect(field("entity")).toBeNull();
  expect(field("template")).not.toBeNull();
});

it("keeps a field as typed when an unrelated update rerenders it", async () => {
  const { el, field } = await mount(5);
  field("entity")!.value = "climate.kit";
  field("label")!.value = "Hea";
  el.entities = [...el.entities, "light.new"];
  el.navigation = [3, 4];
  await el.updateComplete;
  expect(field("entity")!.value).toBe("climate.kit");
  expect(field("label")!.value).toBe("Hea");
});

it("drops an unfinished edit when another button is selected", async () => {
  const { el, field } = await mount(5);
  el.settings = { ...settings, home: { widgets: [], indicators: [heating, { ...heating, button: 6 }] } };
  await el.updateComplete;
  const typed = field("entity")!;
  typed.value = "climate.kit";
  el.selected = 6;
  await el.updateComplete;
  expect(typed.isConnected).toBe(false);
  expect(field("entity")!.value).toBe(heating.condition!.entity);
});

it("edits colours, LED sides and the label", async () => {
  const { field, change, shown } = await mount(5);
  await change("color", "#00ff00");
  expect(shown().color).toBe("#00FF00");
  expect(field("off_color")).toBeNull();
  await change("off", true);
  expect(shown().off_color).toBe("#202020");
  await change("off_color", "#0000ff");
  expect(shown().off_color).toBe("#0000FF");
  await change("off", false);
  expect(shown().off_color).toBeNull();
  await change("front", false);
  expect(shown().sides).toEqual(["wall"]);
  await change("wall", false);
  expect(shown().sides).toEqual(["wall"]);
  expect(field("wall")!.checked).toBe(true);
  expect(field("label_attribute")).toBeNull();
  await change("label_entity", "sensor.t");
  expect(shown().label_entity).toBe("sensor.t");
  expect(field<HTMLSelectElement>("label_attribute")!.value).toBe("");
  await change("label_attribute", "battery");
  expect(shown().label_attribute).toBe("battery");
});

it("edits the press action with fields for its kind", async () => {
  const { root, field, change, shown } = await mount(5);
  expect(field("action_entity")).toBeNull();
  await change("action", "toggle");
  expect(field("action_entity")!.placeholder).toMatch(/condition/);
  await change("action", "run");
  await change("action_entity", "script.night");
  expect(shown().action).toEqual({ kind: "run", entity: "script.night" });
  const runnable = [...root.querySelectorAll("#action_entity-entities option")].map((o) => o.getAttribute("value"));
  expect(runnable).toEqual(["scene.movie", "script.night"]);
  await change("action", "page");
  await change("page", "2");
  expect(shown().action).toEqual({ kind: "page", page: 2 });
});

it("removes the indicator", async () => {
  const { root, emitted } = await mount(5);
  root.querySelector<HTMLButtonElement>("button.remove")!.click();
  expect(emitted.at(-1)!.home!.indicators).toEqual([]);
});

it("supports an action-only button without status display, and toggling status on/off", async () => {
  const { el, root, emitted, field, change } = await mount(6);
  root.querySelector<HTMLButtonElement>("button.add-action")!.click();
  el.settings = emitted.at(-1)!;
  await el.updateComplete;
  const created = el.settings.home!.indicators.find((i) => i.button === 6)!;
  expect(created.condition).toBeNull();
  expect(field("kind")).toBeNull();
  expect(field("color")).toBeNull();
  expect(field<HTMLInputElement>("show_status")!.checked).toBe(false);

  await change("action", "toggle");
  expect(field("action_entity")!.placeholder).toBe("light.living");
  await change("action_entity", "light.lamp");
  expect(el.settings.home!.indicators.find((i) => i.button === 6)!.action).toEqual({
    kind: "toggle",
    entity: "light.lamp",
  });
  const btn6 = root.querySelector<HTMLButtonElement>('button.button[data-position="6"]')!;
  expect(btn6.textContent!.replace(/\s+/g, " ").trim()).toBe("6 · light.lamp");

  await change("show_status", true);
  expect(el.settings.home!.indicators.find((i) => i.button === 6)!.condition).toEqual({
    kind: "on",
    entity: "",
    attribute: "",
  });
  expect(field("kind")).not.toBeNull();
  await change("show_status", false);
  expect(el.settings.home!.indicators.find((i) => i.button === 6)!.condition).toBeNull();
  expect(field("kind")).toBeNull();
});

it("carries an inherited toggleable entity to the action when disabling status display, but not read-only sensors", async () => {
  const { change, shown } = await mount(5);
  await change("action", "toggle");
  expect(shown().action).toEqual({ kind: "toggle", entity: "" });
  await change("show_status", false);
  expect(shown().condition).toBeNull();
  expect(shown().action).toEqual({ kind: "toggle", entity: "climate.living" });

  await change("show_status", true);
  await change("entity", "sensor.t");
  await change("action_entity", "");
  await change("show_status", false);
  expect(shown().action).toEqual({ kind: "toggle", entity: "" });
});

it("disables every field while applying", async () => {
  const { el, root } = await mount(5);
  el.disabled = true;
  await el.updateComplete;
  const fields = [...root.querySelectorAll<HTMLInputElement>(".inspector input, .inspector select, .inspector button")];
  expect(fields.length).toBeGreaterThan(5);
  expect(fields.every((f) => f.disabled)).toBe(true);
});
