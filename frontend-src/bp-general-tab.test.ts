// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import defaults from "../tests/fixtures/settings/default.json";
import "./bp-general-tab";
import type { BpGeneralTab } from "./bp-general-tab";
import type { Settings } from "./types";

const settings = defaults as Settings;

async function mount(s: Settings = settings) {
  const el = document.createElement("bp-general-tab") as BpGeneralTab;
  el.settings = s;
  el.buttons = [3, 4, 5, 6, 7, 8];
  const emitted: Settings[] = [];
  el.addEventListener("settings-changed", (e) => emitted.push((e as CustomEvent).detail.settings));
  document.body.append(el);
  await el.updateComplete;
  const field = <T extends HTMLElement>(name: string) => el.shadowRoot!.querySelector<T>(`[name="${name}"]`)!;
  const change = (name: string, value: string | boolean) => {
    const input = field<HTMLInputElement>(name);
    if (typeof value === "boolean") input.checked = value;
    else input.value = value;
    input.dispatchEvent(new Event("change"));
  };
  return { el, emitted, field, change };
}

afterEach(() => document.body.replaceChildren());

it("emits the inactivity timeout as a number", async () => {
  const { emitted, change } = await mount();
  change("inactivity_timeout", "90");
  expect(emitted.at(-1)?.general.inactivity_timeout).toBe(90);
  expect(emitted.at(-1)?.home).toEqual(settings.home);
});

it("emits brightness fields", async () => {
  const { emitted, change } = await mount();
  change("maximum", "80");
  expect(emitted.at(-1)?.general.brightness.maximum).toBe(80);
  change("night_off", true);
  expect(emitted.at(-1)?.general.brightness.night_off).toBe(true);
  change("sensor", " sensor.lux ");
  expect(emitted.at(-1)?.general.brightness.sensor).toBe("sensor.lux");
  change("sensor", "");
  expect(emitted.at(-1)?.general.brightness.sensor).toBeNull();
});

it("emits an empty number as NaN for the backend to refuse", async () => {
  const { emitted, change } = await mount();
  change("minimum", "");
  expect(emitted.at(-1)?.general.brightness.minimum).toBeNaN();
});

it("shows the fields of the chosen brightness source", async () => {
  const { el, field } = await mount();
  expect(field("dark_lux")).not.toBeNull();
  expect(el.shadowRoot!.querySelector('[name="day_start"]')).toBeNull();
  const sun = { ...settings, general: { ...settings.general, brightness: { ...settings.general.brightness, mode: "sun" } } };
  el.settings = sun as Settings;
  await el.updateComplete;
  expect(field("low_elevation")).not.toBeNull();
  expect(el.shadowRoot!.querySelector('[name="dark_lux"]')).toBeNull();
  el.settings = { ...sun, general: { ...sun.general, brightness: { ...sun.general.brightness, mode: "time" } } } as Settings;
  await el.updateComplete;
  expect(field<HTMLInputElement>("day_start").value).toBe("07:00");
});

it("emits navigation buttons as a pair", async () => {
  const { emitted, change, field } = await mount();
  const options = [...field<HTMLSelectElement>("nav-previous").options].map((o) => o.value);
  expect(options).toEqual(["", "3", "4", "5", "6", "7", "8"]);
  change("nav-previous", "7");
  expect(emitted.at(-1)?.general.navigation).toEqual({ previous: 7, next: 8 });
  change("nav-next", "");
  expect(emitted.at(-1)?.general.navigation).toEqual({ previous: null, next: null });
});

it("shows a side that was moved by picking its button for the other side", async () => {
  const { el, emitted, change, field } = await mount();
  const follow = async () => {
    el.settings = emitted.at(-1);
    await el.updateComplete;
  };
  change("nav-previous", "5");
  await follow();
  change("nav-next", "5");
  await follow();
  expect(emitted.at(-1)?.general.navigation).toEqual({ previous: 6, next: 5 });
  expect(field<HTMLSelectElement>("nav-previous").value).toBe("6");
  expect(field<HTMLSelectElement>("nav-next").value).toBe("5");
});
