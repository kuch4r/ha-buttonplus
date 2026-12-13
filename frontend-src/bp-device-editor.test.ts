// @vitest-environment happy-dom
import { afterEach, expect, it, vi } from "vitest";
import reference from "../tests/fixtures/preview/reference_3.1.9-V2.json";
import defaults from "../tests/fixtures/settings/default.json";
import "./bp-device-editor";
import type { BpDeviceEditor } from "./bp-device-editor";
import type { BpButtonsTab } from "./bp-buttons-tab";
import type { BpDevicePreview } from "./bp-device-preview";
import type { BpGeneralTab } from "./bp-general-tab";
import type { BpHomeTab } from "./bp-home-tab";
import type { BpNotificationsTab } from "./bp-notifications-tab";
import type { DeviceStatus, HomeAssistant, Settings } from "./types";

const live: DeviceStatus = {
  state: "live",
  online: true,
  revision: 3,
  applied_revision: 3,
  problems: [],
  warnings: [],
};

function fakeHass(handlers: Record<string, (msg: Record<string, unknown>) => unknown> = {}) {
  const calls: Record<string, unknown>[] = [];
  const defaultsByType: Record<string, (msg: Record<string, unknown>) => unknown> = {
    "buttonplus/settings/get": () => ({ settings: defaults, revision: 3 }),
    "buttonplus/device/status": () => live,
    "buttonplus/settings/validate": () => ({ problems: [] }),
    "buttonplus/settings/apply": () => ({ revision: 4 }),
  };
  const hass: HomeAssistant = {
    callWS: vi.fn(async (msg: Record<string, unknown>) => {
      calls.push(msg);
      const handler = handlers[msg.type as string] ?? defaultsByType[msg.type as string];
      return handler(msg);
    }) as HomeAssistant["callWS"],
    connection: {
      subscribeMessage: vi.fn(async (callback: (event: never) => void) => {
        callback(reference as never);
        return () => undefined;
      }) as HomeAssistant["connection"]["subscribeMessage"],
    },
  };
  return { hass, calls };
}

const settle = async (el: BpDeviceEditor) => {
  for (let i = 0; i < 5; i++) {
    await new Promise((r) => setTimeout(r, 0));
    await el.updateComplete;
  }
};

async function mount(hass: HomeAssistant) {
  const el = document.createElement("bp-device-editor") as BpDeviceEditor;
  el.hass = hass;
  el.entryId = "entry1";
  document.body.append(el);
  await settle(el);
  const root = el.shadowRoot!;
  const tab = root.querySelector("bp-general-tab") as BpGeneralTab;
  const edit = async (patch: Partial<Settings["general"]>) => {
    const settings = { ...(defaults as Settings), general: { ...(defaults as Settings).general, ...patch } };
    tab.dispatchEvent(new CustomEvent("settings-changed", { detail: { settings } }));
    await settle(el);
  };
  const apply = async () => {
    root.querySelector<HTMLButtonElement>("button.apply")!.click();
    await settle(el);
  };
  return { el, root, tab, edit, apply };
}

afterEach(() => document.body.replaceChildren());

it("loads the draft, the status banner and the preview", async () => {
  const { root, tab } = await mount(fakeHass().hass);
  expect(tab.settings).toEqual(defaults);
  expect(tab.buttons).toEqual([3, 4, 5, 6, 7, 8]);
  expect(root.querySelector(".banner.ok")?.textContent).toMatch(/up to date/);
  expect(root.querySelector("bp-device-preview")).not.toBeNull();
});

it("applies the edited settings with the revision they were loaded at", async () => {
  const { hass, calls } = fakeHass();
  const { edit, apply } = await mount(hass);
  await edit({ inactivity_timeout: 60 });
  await apply();
  const sent = calls.find((c) => c.type === "buttonplus/settings/apply")!;
  expect(sent.revision).toBe(3);
  expect((sent.settings as Settings).general.inactivity_timeout).toBe(60);
  await edit({ inactivity_timeout: 90 });
  await apply();
  expect(calls.filter((c) => c.type === "buttonplus/settings/apply").at(-1)!.revision).toBe(4);
});

it("shows an apply error and retries from the draft it saved", async () => {
  const { hass, calls } = fakeHass({
    "buttonplus/settings/apply": (msg) =>
      Promise.reject({
        code: "apply_failed",
        message: "Device rejected the config",
        translation_key: "apply_failed",
        translation_placeholders: { error: "Device rejected the config", revision: (msg.revision as number) + 1 },
      }),
  });
  const { root, edit, apply } = await mount(hass);
  await edit({ inactivity_timeout: 60 });
  await apply();
  expect(root.querySelector('[role="alert"]')?.textContent).toMatch(/Device rejected the config/);
  expect(root.querySelector(".reload")).toBeNull();
  await apply();
  expect(calls.filter((c) => c.type === "buttonplus/settings/apply").map((c) => c.revision)).toEqual([3, 4]);
});

it("offers a reload when the settings were changed elsewhere", async () => {
  const { hass, calls } = fakeHass({
    "buttonplus/settings/apply": () => Promise.reject({ code: "stale_revision", message: "Changed elsewhere" }),
  });
  const { root, edit, apply } = await mount(hass);
  await edit({ inactivity_timeout: 60 });
  await apply();
  root.querySelector<HTMLButtonElement>(".reload")!.click();
  await settle(root.host as BpDeviceEditor);
  expect(calls.filter((c) => c.type === "buttonplus/settings/get")).toHaveLength(2);
  expect(root.querySelector('[role="alert"]')).toBeNull();
});

it("lists problems and blocks apply until they are fixed", async () => {
  const { hass } = fakeHass({
    "buttonplus/settings/validate": (msg) =>
      (msg.settings as Settings).general.navigation.previous === 1
        ? { problems: [{ code: "nav_button_missing", ref: "general/navigation" }] }
        : { problems: [] },
  });
  const { root, edit } = await mount(hass);
  await edit({ navigation: { previous: 1, next: 2 } });
  expect(root.querySelector(".problems")?.textContent).toMatch(/navigation button/);
  expect(root.querySelector<HTMLButtonElement>("button.apply")!.disabled).toBe(true);
  await edit({ navigation: { previous: 5, next: 6 } });
  expect(root.querySelector(".problems")).toBeNull();
  expect(root.querySelector<HTMLButtonElement>("button.apply")!.disabled).toBe(false);
});

it("shows warnings without blocking apply", async () => {
  const { hass } = fakeHass({
    "buttonplus/device/status": () => ({ ...live, warnings: [{ code: "template_error", ref: "{{ x }}" }] }),
  });
  const { root, edit } = await mount(hass);
  expect(root.querySelector(".warnings")?.textContent).toMatch(/template fails/);
  await edit({ inactivity_timeout: 60 });
  expect(root.querySelector<HTMLButtonElement>("button.apply")!.disabled).toBe(false);
});

it("shows malformed settings and blocks apply", async () => {
  const { hass } = fakeHass({
    "buttonplus/settings/validate": () => Promise.reject({ code: "invalid_settings", message: "Expected an integer" }),
  });
  const { root, edit } = await mount(hass);
  await edit({ inactivity_timeout: NaN });
  expect(root.querySelector(".invalid")?.textContent).toMatch(/Expected an integer/);
  expect(root.querySelector<HTMLButtonElement>("button.apply")!.disabled).toBe(true);
});

it("saves a widget dragged in the preview and shows it there before Apply", async () => {
  const { hass, calls } = fakeHass();
  const { el, root, apply } = await mount(hass);
  const preview = root.querySelector("bp-device-preview") as BpDevicePreview;
  expect(preview.editable).toBe(true);
  const detail = { id: "clock", x: 0, y: 20, width: 80 };
  preview.dispatchEvent(new CustomEvent("widget-changed", { detail, bubbles: true, composed: true }));
  await settle(el);
  expect(preview.model!.items[0]).toMatchObject({ slot: "home/clock", y: 20, width: 80 });
  const validated = calls.filter((c) => c.type === "buttonplus/settings/validate").at(-1)!;
  expect((validated.settings as Settings).home!.widgets[0]).toMatchObject({ id: "clock", x: 0, y: 20, width: 80 });
  await apply();
  const sent = calls.find((c) => c.type === "buttonplus/settings/apply")!;
  expect((sent.settings as Settings).home!.widgets[0]).toMatchObject({ y: 20, width: 80, source: "clock" });
});

it("follows another panel's saved widget move while this draft is untouched", async () => {
  const { hass } = fakeHass();
  let push: (model: unknown) => void = () => undefined;
  hass.connection.subscribeMessage = vi.fn(async (callback: (event: never) => void) => {
    push = callback as (model: unknown) => void;
    callback(reference as never);
    return () => undefined;
  }) as HomeAssistant["connection"]["subscribeMessage"];
  const { el, root } = await mount(hass);
  push({ ...reference, items: [{ ...reference.items[0], y: 30 }] });
  await settle(el);
  const preview = root.querySelector("bp-device-preview") as BpDevicePreview;
  expect(preview.model!.items[0]).toMatchObject({ y: 30 });
});

it("edits a widget picked in the preview in the Home inspector", async () => {
  const { hass, calls } = fakeHass();
  const { el, root } = await mount(hass);
  const preview = root.querySelector("bp-device-preview") as BpDevicePreview;
  const home = root.querySelector("bp-home-tab") as BpHomeTab;
  expect(home.selected).toBeUndefined();
  preview.dispatchEvent(new CustomEvent("widget-selected", { detail: { id: "clock" }, bubbles: true, composed: true }));
  await settle(el);
  expect(home.selected).toBe("clock");
  expect(preview.selected).toBe("clock");
  const fontsize = home.shadowRoot!.querySelector<HTMLInputElement>('[name="fontsize"]')!;
  fontsize.value = "4";
  fontsize.dispatchEvent(new Event("change"));
  await settle(el);
  const validated = calls.filter((c) => c.type === "buttonplus/settings/validate").at(-1)!;
  expect((validated.settings as Settings).home!.widgets[0]).toMatchObject({ id: "clock", fontsize: 4 });
});

it("adds an indicator to a button picked in the preview", async () => {
  const { hass, calls } = fakeHass();
  const { el, root } = await mount(hass);
  const preview = root.querySelector("bp-device-preview") as BpDevicePreview;
  const buttons = root.querySelector("bp-buttons-tab") as BpButtonsTab;
  expect(buttons.buttons).toEqual([3, 4, 5, 6, 7, 8]);
  expect(buttons.navigation).toEqual([3, 4]);
  preview.dispatchEvent(new CustomEvent("button-selected", { detail: { position: 5 }, bubbles: true, composed: true }));
  await settle(el);
  expect(buttons.selected).toBe(5);
  expect(preview.selectedButton).toBe(5);
  buttons.shadowRoot!.querySelector<HTMLButtonElement>("button.add")!.click();
  await settle(el);
  const validated = calls.filter((c) => c.type === "buttonplus/settings/validate").at(-1)!;
  expect((validated.settings as Settings).home!.indicators).toMatchObject([{ button: 5, condition: { kind: "on" } }]);
});

it("adds a notification rule and validates it", async () => {
  const { hass, calls } = fakeHass();
  const { el, root } = await mount(hass);
  const tab = root.querySelector("bp-notifications-tab") as BpNotificationsTab;
  expect(tab.buttons).toEqual([3, 4, 5, 6, 7, 8]);
  tab.shadowRoot!.querySelector<HTMLButtonElement>("button.add")!.click();
  await settle(el);
  const validated = calls.filter((c) => c.type === "buttonplus/settings/validate").at(-1)!;
  expect((validated.settings as Settings).general.notifications).toMatchObject([
    { id: "rule_1", trigger: { kind: "update" } },
  ]);
  expect(tab.settings!.general.notifications).toHaveLength(1);
});
