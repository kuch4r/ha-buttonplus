// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import "./bp-notifications-tab";
import type { BpNotificationsTab } from "./bp-notifications-tab";
import type { NotificationRule, Settings } from "./types";

const co2: NotificationRule = {
  id: "co2",
  trigger: { kind: "above", entity: "sensor.co2", attribute: "", value: 1000 },
  color: "#FF0000",
  sides: ["wall"],
  buttons: [],
  clear: "auto",
  text: "Open a window",
};
const updates: NotificationRule = { ...co2, id: "updates", trigger: { kind: "update" }, text: "" };

const settings = { general: { notifications: [co2, updates] }, home: null } as unknown as Settings;

async function mount() {
  const el = document.createElement("bp-notifications-tab") as BpNotificationsTab;
  el.settings = settings;
  el.buttons = [3, 4, 5, 6];
  el.entities = ["sensor.co2", "binary_sensor.door"];
  const emitted: Settings[] = [];
  el.addEventListener("settings-changed", (e) => {
    emitted.push((e as CustomEvent).detail.settings);
    el.settings = emitted.at(-1)!;
  });
  document.body.append(el);
  await el.updateComplete;
  const root = el.shadowRoot!;
  const field = <T extends HTMLElement = HTMLInputElement>(name: string) => root.querySelector<T>(`[name="${name}"]`);
  const change = async (name: string, value: string | boolean) => {
    const input = field<HTMLInputElement>(name)!;
    if (typeof value === "boolean") input.checked = value;
    else input.value = value;
    input.dispatchEvent(new Event("change"));
    await el.updateComplete;
  };
  const click = async (selector: string) => {
    root.querySelector<HTMLButtonElement>(selector)!.click();
    await el.updateComplete;
  };
  const rules = () => emitted.at(-1)!.general.notifications;
  return { el, root, emitted, field, change, click, rules };
}

afterEach(() => document.body.replaceChildren());

it("lists the rules in priority order and selects one", async () => {
  const { root, click, field } = await mount();
  const labels = [...root.querySelectorAll("button.rule")].map((b) => b.textContent!.replace(/\s+/g, " ").trim());
  expect(labels).toEqual(["co2 · sensor.co2", "updates · Any update is available"]);
  expect(root.querySelector(".inspector")).toBeNull();
  await click('button.rule[data-id="co2"]');
  expect(root.querySelector(".inspector legend")!.textContent).toBe("Rule co2");
  expect(field("value")!.value).toBe("1000");
  expect(field("text")!.value).toBe("Open a window");
});

it("reorders rules; the ends cannot move further", async () => {
  const { root, click, rules } = await mount();
  expect(root.querySelector<HTMLButtonElement>('[aria-label="Move co2 up"]')!.disabled).toBe(true);
  expect(root.querySelector<HTMLButtonElement>('[aria-label="Move updates down"]')!.disabled).toBe(true);
  await click('[aria-label="Move updates up"]');
  expect(rules().map((r) => r.id)).toEqual(["updates", "co2"]);
});

it("adds a rule last and selects it", async () => {
  const { root, click, rules } = await mount();
  await click("button.add");
  expect(rules().map((r) => r.id)).toEqual(["co2", "updates", "rule_1"]);
  expect(root.querySelector(".inspector legend")!.textContent).toBe("Rule rule_1");
});

it("edits the trigger and switches its kind", async () => {
  const { click, change, field, rules } = await mount();
  await click('button.rule[data-id="co2"]');
  await change("entity", " sensor.pm25 ");
  expect(field("entity")!.value).toBe("sensor.pm25");
  await change("value", "35");
  expect(rules()[0].trigger).toEqual({ kind: "above", entity: "sensor.pm25", attribute: "", value: 35 });
  await change("kind", "notification");
  expect(rules()[0].trigger).toEqual({ kind: "notification" });
  expect(field("entity")).toBeNull();
  await change("kind", "template");
  await change("template", "{{ is_state('lock.front', 'unlocked') }}");
  expect(rules()[0].trigger).toEqual({ kind: "template", template: "{{ is_state('lock.front', 'unlocked') }}" });
});

it("edits colour, sides, buttons, clearing and text", async () => {
  const { root, click, change, field, rules } = await mount();
  await click('button.rule[data-id="co2"]');
  expect(root.querySelector(".leds span")!.textContent).toMatch(/every button/);
  await change("color", "#00ff00");
  await change("front", true);
  await change("wall", false);
  await change("front", false);
  expect(field("front")!.checked).toBe(true);
  await change("button-5", true);
  await change("button-3", true);
  await change("clear", "press");
  await change("text", "Ventilate");
  expect(rules()[0]).toMatchObject({
    color: "#00FF00",
    sides: ["front"],
    buttons: [3, 5],
    clear: "press",
    text: "Ventilate",
  });
});

it("keeps a ticked button that is not on the device untickable", async () => {
  const { el, root, click, change, rules } = await mount();
  el.settings = { ...settings, general: { notifications: [{ ...co2, buttons: [9] }] } } as unknown as Settings;
  await el.updateComplete;
  await click('button.rule[data-id="co2"]');
  expect(root.querySelector('[name="button-9"]')!.parentElement!.textContent).toMatch(/not on the device/);
  await change("button-9", false);
  expect(rules()[0].buttons).toEqual([]);
});

it("renames a rule and keeps it selected", async () => {
  const { root, click, change, rules } = await mount();
  await click('button.rule[data-id="co2"]');
  await change("id", " air ");
  expect(rules()[0].id).toBe("air");
  expect(root.querySelector(".inspector legend")!.textContent).toBe("Rule air");
});

it("refuses a name another rule has", async () => {
  const { root, click, change, field, emitted } = await mount();
  await click('button.rule[data-id="co2"]');
  await change("id", "updates");
  expect(emitted).toEqual([]);
  expect(field("id")!.value).toBe("co2");
  expect(root.querySelector(".clash")!.textContent).toMatch(/already called updates/);
  await change("id", "air");
  expect(root.querySelector(".clash")).toBeNull();
});

it("removes a rule", async () => {
  const { root, click, rules } = await mount();
  await click('button.rule[data-id="updates"]');
  await click("button.remove");
  expect(rules().map((r) => r.id)).toEqual(["co2"]);
  expect(root.querySelector(".inspector")).toBeNull();
});

it("disables every control while applying", async () => {
  const { el, root, click } = await mount();
  await click('button.rule[data-id="co2"]');
  el.disabled = true;
  await el.updateComplete;
  const controls = [...root.querySelectorAll<HTMLInputElement>("input, select, textarea, button:not(.rule)")];
  expect(controls.length).toBeGreaterThan(10);
  expect(controls.every((c) => c.disabled)).toBe(true);
});
