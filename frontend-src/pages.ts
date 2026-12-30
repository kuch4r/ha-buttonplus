import type {
  FeaturePage,
  LightButton,
  LightButtonKind,
  LightsSettings,
  PageModel,
  PageType,
  Settings,
  ThermostatButtons,
  ThermostatSettings,
  WeatherSettings,
} from "./types";

export const THERMOSTAT_ROLES: [keyof ThermostatButtons, string][] = [
  ["up", "+ (raise target)"],
  ["down", "- (lower target)"],
  ["power", "On/Off"],
  ["mode", "Mode cycle"],
];

export const LIGHT_BUTTON_KINDS: [LightButtonKind, string][] = [
  ["scenes", "Scene / cycle"],
  ["light", "Light toggle"],
  ["dim_up", "Dim +"],
  ["dim_down", "Dim -"],
];

export const defaultThermostatConfig = (): ThermostatSettings => ({
  entity: "",
  step: 0.5,
  window_sensors: [],
  vacation_presets: ["away"],
  pm25_entity: "",
  co2_entity: "",
  buttons: { up: null, down: null, power: null, mode: null },
});

export const defaultWeatherConfig = (): WeatherSettings => ({
  entity: "",
  temperature_entity: "",
  rain_threshold: 50,
});

export const defaultLightsConfig = (): LightsSettings => ({
  dim_entity: "",
  dim_step: 10,
  buttons: [],
});

export const defaultLightButton = (button: number, kind: LightButtonKind = "light"): LightButton => ({
  button,
  kind,
  entity: "",
  scenes: [],
  label: "",
  color: "#FFCC00",
});

export function featurePages(settings: Settings): FeaturePage[] {
  return settings.pages ?? [];
}

export function newPageId(pages: FeaturePage[], type: PageType): string {
  const taken = new Set(pages.map((p) => p.id));
  if (!taken.has(type)) return type;
  let n = 2;
  while (taken.has(`${type}_${n}`)) n++;
  return `${type}_${n}`;
}

export function addPage(settings: Settings, type: PageType): Settings {
  const pages = featurePages(settings);
  const id = newPageId(pages, type);
  const page: FeaturePage =
    type === "thermostat"
      ? { id, type, config: defaultThermostatConfig() }
      : type === "weather"
        ? { id, type, config: defaultWeatherConfig() }
        : { id, type, config: defaultLightsConfig() };
  return { ...settings, pages: [...pages, page] };
}

function remapShortcuts(settings: Settings, map: (page: number) => number | null): Settings {
  const home = settings.home;
  if (!home?.indicators?.length) return settings;
  let changed = false;
  const indicators = home.indicators.map((ind) => {
    if (ind.action.kind !== "page" || ind.action.page === undefined) return ind;
    const mapped = map(ind.action.page);
    if (mapped === ind.action.page) return ind;
    changed = true;
    return { ...ind, action: mapped === null ? { kind: "none" as const } : { ...ind.action, page: mapped } };
  });
  return changed ? { ...settings, home: { ...home, indicators } } : settings;
}

export function removePage(settings: Settings, id: string): Settings {
  const pages = featurePages(settings);
  const idx = pages.findIndex((p) => p.id === id);
  if (idx < 0) return settings;
  const removed = 2 + idx;
  const updated = { ...settings, pages: pages.filter((p) => p.id !== id) };
  return remapShortcuts(updated, (p) => (p === removed ? null : p > removed ? p - 1 : p));
}

export function movePage(settings: Settings, id: string, delta: -1 | 1): Settings {
  const pages = [...featurePages(settings)];
  const idx = pages.findIndex((p) => p.id === id);
  const next = idx + delta;
  if (idx < 0 || next < 0 || next >= pages.length) return settings;
  [pages[idx], pages[next]] = [pages[next], pages[idx]];
  const a = 2 + idx;
  const b = 2 + next;
  return remapShortcuts({ ...settings, pages }, (p) => (p === a ? b : p === b ? a : p));
}

export function patchPageConfig(
  settings: Settings,
  id: string,
  patch: Partial<ThermostatSettings> | Partial<WeatherSettings> | Partial<LightsSettings>,
): Settings {
  return {
    ...settings,
    pages: featurePages(settings).map((p) => {
      if (p.id !== id) return p;
      if (p.type === "thermostat") {
        return { ...p, config: { ...p.config, ...(patch as Partial<ThermostatSettings>) } };
      }
      if (p.type === "weather") {
        return { ...p, config: { ...p.config, ...(patch as Partial<WeatherSettings>) } };
      }
      return { ...p, config: { ...p.config, ...(patch as Partial<LightsSettings>) } };
    }),
  };
}

export function setLightButton(settings: Settings, id: string, btn: LightButton): Settings {
  return {
    ...settings,
    pages: featurePages(settings).map((p) => {
      if (p.id !== id || p.type !== "lights") return p;
      const others = p.config.buttons.filter((b) => b.button !== btn.button);
      const buttons = [...others, btn].sort((a, b) => a.button - b.button);
      return { ...p, config: { ...p.config, buttons } };
    }),
  };
}

export function removeLightButton(settings: Settings, id: string, pos: number): Settings {
  return {
    ...settings,
    pages: featurePages(settings).map((p) => {
      if (p.id !== id || p.type !== "lights") return p;
      return { ...p, config: { ...p.config, buttons: p.config.buttons.filter((b) => b.button !== pos) } };
    }),
  };
}

export function assignThermostatButton(
  settings: Settings,
  id: string,
  role: keyof ThermostatButtons,
  pos: number | null,
): Settings {
  return {
    ...settings,
    pages: featurePages(settings).map((p) => {
      if (p.id !== id || p.type !== "thermostat") return p;
      const buttons = { ...p.config.buttons };
      if (pos !== null) {
        for (const [k] of THERMOSTAT_ROLES) {
          if (buttons[k] === pos) buttons[k] = null;
        }
      }
      buttons[role] = pos;
      return { ...p, config: { ...p.config, buttons } };
    }),
  };
}

export function pageNumber(settings: Settings, id: string): number {
  if (id === "home") return 1;
  const idx = featurePages(settings).findIndex((p) => p.id === id);
  return idx >= 0 ? 2 + idx : 1;
}

/**
 * Resolve the page number in the saved preview model by slot prefix (`<id>/...`).
 * Falls back to button page numbers on display-less devices without screen items.
 */
export function previewPageNumber(model: PageModel | undefined, id: string, settings?: Settings): number {
  if (id === "home") return 1;
  const item = model?.items.find((i) => i.slot.startsWith(`${id}/`));
  if (item) return item.page;
  if (settings && model && !model.items.some((i) => i.page > 1)) {
    const n = pageNumber(settings, id);
    if (model.buttons.some((b) => b.page === n)) return n;
  }
  return -1;
}
