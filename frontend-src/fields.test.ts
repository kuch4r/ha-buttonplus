// @vitest-environment happy-dom
import { html, render } from "lit";
import { afterEach, expect, it } from "vitest";
import { attributeField, entityField, type EntityContext } from "./fields";
import type { HomeAssistant } from "./types";

const hass = {
  states: {
    "climate.living": {
      state: "heat",
      attributes: { hvac_action: "heating", current_temperature: 21.5, friendly_name: "Living", icon: "mdi:x" },
    },
    "sensor.t": { state: "21.5", attributes: { unit_of_measurement: "°C" } },
    "weather.home": { state: "sunny", attributes: {} },
  },
} as unknown as HomeAssistant;
const ctx: EntityContext = { hass, entities: Object.keys(hass.states!), disabled: false };

const mount = (template: unknown) => {
  const host = document.createElement("div");
  document.body.append(host);
  render(template, host);
  return host;
};

afterEach(() => document.body.replaceChildren());

// happy-dom mis-reports which option is selected, so the default (`selected` attribute) is checked.
const options = (host: HTMLElement) =>
  [...host.querySelectorAll("option")].map((o) => [o.value, o.textContent, o.hasAttribute("selected")]);

it("offers the state and the entity's attributes with their current values", () => {
  const host = mount(attributeField("attribute", "Compare", "climate.living", "", () => {}, ctx));
  expect(options(host)).toEqual([
    ["", "State (now heat)", true],
    ["current_temperature", "Current temperature (now 21.5)", false],
    ["friendly_name", "Friendly name (now Living)", false],
    ["hvac_action", "Hvac action (now heating)", false],
    ["icon", "Icon (now mdi:x)", false],
  ]);
});

it("shows the state with its unit", () => {
  const host = mount(attributeField("attribute", "Shows", "sensor.t", "", () => {}, ctx));
  expect(options(host)[0]).toEqual(["", "State (now 21.5 °C)", true]);
});

it("keeps a saved attribute the entity no longer has, and one of an unknown entity", () => {
  let host = mount(attributeField("attribute", "Compare", "climate.living", "preset_mode", () => {}, ctx));
  expect(options(host).at(-1)).toEqual(["preset_mode", "Preset mode (not on this entity now)", true]);
  host = mount(attributeField("attribute", "Compare", "sensor.gone", "battery", () => {}, ctx));
  expect(options(host)).toEqual([
    ["", "State", false],
    ["battery", "Battery", true],
  ]);
});

it("reports the picked attribute, empty for the state", () => {
  const picked: string[] = [];
  const host = mount(
    attributeField("attribute", "Compare", "climate.living", "hvac_action", (v) => picked.push(v), ctx),
  );
  const select = host.querySelector("select")!;
  select.value = "";
  select.dispatchEvent(new Event("change"));
  expect(picked).toEqual([""]);
});

it("falls back to an input suggesting the filtered entities, sorted", () => {
  const changed: string[] = [];
  const host = mount(
    html`${entityField("entity", "Weather", "", (v) => changed.push(v), { ...ctx, hass: undefined }, { domains: ["weather"] })}`,
  );
  const input = host.querySelector("input")!;
  expect(input.getAttribute("list")).toBe("entity-entities");
  expect([...host.querySelectorAll("datalist option")].map((o) => o.getAttribute("value"))).toEqual(["weather.home"]);
  input.value = " weather.home ";
  input.dispatchEvent(new Event("change"));
  expect(changed).toEqual(["weather.home"]);
});

it("falls back to suggesting only entities of the given device classes", () => {
  const states = {
    "sensor.lux": { state: "120", attributes: { device_class: "illuminance" } },
    "sensor.t": { state: "21.5", attributes: { device_class: "temperature" } },
  };
  const own = { ...ctx, hass: { states } as unknown as HomeAssistant, entities: Object.keys(states) };
  const host = mount(
    entityField("sensor", "Illuminance sensor", "", () => {}, own, {
      domains: ["sensor"],
      deviceClasses: ["illuminance"],
    }),
  );
  expect([...host.querySelectorAll("datalist option")].map((o) => o.getAttribute("value"))).toEqual(["sensor.lux"]);
});

it("uses HA's entity picker once it is loaded", () => {
  customElements.define("ha-entity-picker", class extends HTMLElement {});
  const changed: string[] = [];
  const host = mount(
    entityField("action_entity", "Script or scene", "script.night", (v) => changed.push(v), ctx, {
      domains: ["script", "scene"],
    }),
  );
  expect(host.querySelector("input")).toBeNull();
  const picker = host.querySelector("ha-entity-picker") as HTMLElement & Record<string, unknown>;
  expect(picker.getAttribute("name")).toBe("action_entity");
  expect(picker.hasAttribute("allow-custom-entity")).toBe(true);
  expect(picker.value).toBe("script.night");
  expect(picker.includeDomains).toEqual(["script", "scene"]);
  expect(picker.includeDeviceClasses).toBeUndefined();
  expect(picker.hass).toBe(hass);
  const outer: Event[] = [];
  host.addEventListener("value-changed", (e) => outer.push(e));
  picker.dispatchEvent(new CustomEvent("value-changed", { detail: { value: "scene.movie" }, bubbles: true }));
  picker.dispatchEvent(new CustomEvent("value-changed", { detail: { value: undefined }, bubbles: true }));
  expect(changed).toEqual(["scene.movie", ""]);
  expect(outer).toEqual([]);
});
