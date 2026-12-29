import type {
  FeaturePage,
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
      : { id, type, config: defaultWeatherConfig() };
  return { ...settings, pages: [...pages, page] };
}

export function removePage(settings: Settings, id: string): Settings {
  return { ...settings, pages: featurePages(settings).filter((p) => p.id !== id) };
}

export function movePage(settings: Settings, id: string, delta: -1 | 1): Settings {
  const pages = [...featurePages(settings)];
  const idx = pages.findIndex((p) => p.id === id);
  const next = idx + delta;
  if (idx < 0 || next < 0 || next >= pages.length) return settings;
  [pages[idx], pages[next]] = [pages[next], pages[idx]];
  return { ...settings, pages };
}

export function patchPageConfig(
  settings: Settings,
  id: string,
  patch: Partial<ThermostatSettings> | Partial<WeatherSettings>,
): Settings {
  return {
    ...settings,
    pages: featurePages(settings).map((p) => {
      if (p.id !== id) return p;
      if (p.type === "thermostat") {
        return { ...p, config: { ...p.config, ...(patch as Partial<ThermostatSettings>) } };
      }
      return { ...p, config: { ...p.config, ...(patch as Partial<WeatherSettings>) } };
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
