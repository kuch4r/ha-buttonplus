// @vitest-environment happy-dom
import { afterEach, describe, expect, it } from "vitest";
import defaultFixture from "../tests/fixtures/settings/default.json";
import "./bp-pages-tab";
import type { BpPagesTab } from "./bp-pages-tab";
import type { Settings } from "./types";

const base = (): Settings => structuredClone(defaultFixture) as Settings;

afterEach(() => {
  document.body.innerHTML = "";
});

async function mount(settings: Settings, selectedPage = "home"): Promise<BpPagesTab> {
  const el = document.createElement("bp-pages-tab") as BpPagesTab;
  el.settings = settings;
  el.buttons = [2, 3, 5, 6, 7, 8];
  el.navigation = [2, 3];
  el.entities = ["climate.kitchen", "weather.home", "sensor.outdoor", "sensor.pm25"];
  el.selectedPage = selectedPage;
  document.body.appendChild(el);
  await el.updateComplete;
  return el;
}

describe("bp-pages-tab", () => {
  it("adds Thermostat and Weather pages and edits their forms", async () => {
    let current = base();
    let selected = "home";
    const el = await mount(current, selected);
    el.addEventListener("settings-changed", (e) => {
      current = (e as CustomEvent<{ settings: Settings }>).detail.settings;
      el.settings = current;
    });
    el.addEventListener("page-selected", (e) => {
      selected = (e as CustomEvent<{ pageId: string }>).detail.pageId;
      el.selectedPage = selected;
    });

    // Add a Thermostat page
    const addButtons = Array.from(el.shadowRoot!.querySelectorAll<HTMLButtonElement>("button.add"));
    addButtons[0].click();
    await el.updateComplete;
    expect(selected).toBe("thermostat");
    expect(current.pages).toHaveLength(1);

    // Edit climate entity and assign '+' button
    const entityInput = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="entity"]')!;
    entityInput.value = "climate.kitchen";
    entityInput.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const upSelect = el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="btn_up"]')!;
    upSelect.value = "5";
    upSelect.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const first = current.pages![0];
    expect(first.type).toBe("thermostat");
    if (first.type === "thermostat") {
      expect(first.config.entity).toBe("climate.kitchen");
      expect(first.config.buttons.up).toBe(5);
    }

    // Add a second Thermostat and verify its button selector resets instead of keeping page 1's value
    addButtons[0].click();
    await el.updateComplete;
    expect(el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="btn_up"]')!.value).toBe("");

    // Add a Weather page
    addButtons[1].click();
    await el.updateComplete;
    expect(current.pages?.map((p) => p.id)).toEqual(["thermostat", "thermostat_2", "weather"]);
    expect(selected).toBe("weather");

    // Edit Weather rain threshold
    const threshold = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="rain_threshold"]')!;
    threshold.value = "65";
    threshold.dispatchEvent(new Event("change"));
    await el.updateComplete;
    const weather = current.pages![2];
    expect(weather.type).toBe("weather");
    if (weather.type === "weather") {
      expect(weather.config.rain_threshold).toBe(65);
    }

    // Reorder Weather left and remove thermostat_2
    el.shadowRoot!.querySelector<HTMLButtonElement>('button[aria-label="Move weather left"]')!.click();
    await el.updateComplete;
    expect(current.pages?.map((p) => p.id)).toEqual(["thermostat", "weather", "thermostat_2"]);

    el.shadowRoot!.querySelector<HTMLButtonElement>('button[aria-label="Remove thermostat_2"]')!.click();
    await el.updateComplete;
    expect(current.pages?.map((p) => p.id)).toEqual(["thermostat", "weather"]);
  });

  it("keeps a navigation-reserved thermostat button visible so it can be cleared", async () => {
    let current = base();
    current = {
      ...current,
      pages: [
        {
          id: "thermostat",
          type: "thermostat",
          config: {
            entity: "climate.kitchen",
            step: 0.5,
            window_sensors: [],
            vacation_presets: ["away"],
            pm25_entity: "",
            co2_entity: "",
            buttons: { up: 2, down: null, power: null, mode: null },
          },
        },
        {
          id: "thermostat_2",
          type: "thermostat",
          config: {
            entity: "climate.bedroom",
            step: 0.5,
            window_sensors: [],
            vacation_presets: ["away"],
            pm25_entity: "",
            co2_entity: "",
            buttons: { up: 3, down: null, power: null, mode: null },
          },
        },
      ],
    };
    const el = await mount(current, "thermostat");
    el.addEventListener("settings-changed", (e) => {
      current = (e as CustomEvent<{ settings: Settings }>).detail.settings;
      el.settings = current;
    });
    const upSelect = el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="btn_up"]')!;
    expect(upSelect.value).toBe("2");
    el.selectedPage = "thermostat_2";
    await el.updateComplete;
    expect(el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="btn_up"]')!.value).toBe("3");
    el.selectedPage = "thermostat";
    await el.updateComplete;
    const backSelect = el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="btn_up"]')!;
    expect(backSelect.value).toBe("2");
    backSelect.value = "";
    backSelect.dispatchEvent(new Event("change"));
    await el.updateComplete;
    const page = current.pages![0];
    expect(page.type === "thermostat" && page.config.buttons.up).toBeNull();
  });

  it("adds a Lights page and edits dim target, step, scenes, light toggle, and page switching", async () => {
    let current = base();
    let selected = "home";
    const el = await mount(current, selected);
    el.entities = ["light.room", "light.island", "scene.relax", "scene.bright"];
    el.addEventListener("settings-changed", (e) => {
      current = (e as CustomEvent<{ settings: Settings }>).detail.settings;
      el.settings = current;
    });
    el.addEventListener("page-selected", (e) => {
      selected = (e as CustomEvent<{ pageId: string }>).detail.pageId;
      el.selectedPage = selected;
    });

    const addButtons = Array.from(el.shadowRoot!.querySelectorAll<HTMLButtonElement>("button.add"));
    addButtons[2].click();
    await el.updateComplete;
    expect(selected).toBe("lights");

    const dimInput = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="dim_entity"]')!;
    dimInput.value = "light.room";
    dimInput.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const stepInput = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="dim_step"]')!;
    stepInput.value = "100";
    stepInput.dispatchEvent(new Event("change"));
    await el.updateComplete;
    expect(stepInput.value).toBe("10");

    stepInput.value = "20";
    stepInput.dispatchEvent(new Event("change"));
    await el.updateComplete;

    // Preview button selection highlights the matching Lights button card
    el.selectedButton = 5;
    await el.updateComplete;
    expect(el.shadowRoot!.querySelector('.light-btn[data-button="5"]')?.classList.contains("selected")).toBe(true);

    const kind5 = el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="light_kind_5"]')!;
    kind5.value = "scenes";
    kind5.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const scenes5 = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="light_scenes_5"]')!;
    scenes5.value = "scene.relax, scene.bright, scene.relax";
    scenes5.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const kind6 = el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="light_kind_6"]')!;
    kind6.value = "light";
    kind6.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const light6 = el.shadowRoot!.querySelector<HTMLInputElement>('input[name="light_entity_6"]')!;
    light6.value = "light.island";
    light6.dispatchEvent(new Event("change"));
    await el.updateComplete;

    const page = current.pages![0];
    expect(page.type).toBe("lights");
    if (page.type === "lights") {
      expect(page.config.dim_entity).toBe("light.room");
      expect(page.config.dim_step).toBe(20);
      expect(page.config.buttons).toHaveLength(2);
      expect(page.config.buttons[0].scenes).toEqual(["scene.relax", "scene.bright"]);
      expect(page.config.buttons[1].entity).toBe("light.island");
    }

    // Adding a second Lights page resets button kind selects
    addButtons[2].click();
    await el.updateComplete;
    expect(el.shadowRoot!.querySelector<HTMLSelectElement>('select[name="light_kind_5"]')!.value).toBe("");
  });
});
