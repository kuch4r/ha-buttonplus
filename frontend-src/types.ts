import type { HomeWidget } from "./home-geometry";

export interface HassEntity {
  state: string;
  attributes: Record<string, unknown>;
}

export interface HomeAssistant {
  states?: Record<string, HassEntity>;
  callWS<T>(msg: Record<string, unknown>): Promise<T>;
  connection: {
    subscribeMessage<T>(callback: (event: T) => void, msg: Record<string, unknown>): Promise<() => void>;
  };
}

export interface Device {
  entry_id: string;
  title: string;
  macid: string;
  host: string;
  firmware: string | null;
  online: boolean;
  connectors: unknown[];
}

export interface PreviewItem {
  displayitemid: string;
  slot: string; // "<page ref>/<slot>", e.g. "home/<widget id>"
  page: number;
  x: number;
  y: number;
  width: number;
  fontsize: number;
  label: string;
  unit: string;
  value: string; // padded with spaces for centred or right text, as the device gets it
}

export interface PreviewButton {
  buttonid: string;
  position: number;
  page: number;
  label: string;
  toplabel: string;
  svg: string;
  leds?: Partial<Record<"front" | "wall", string>>; // "#RRGGBB", only for LEDs HA drives
}

export interface PageModel {
  connectors: number[];
  items: PreviewItem[];
  buttons: PreviewButton[];
}

export type BrightnessMode = "lux" | "sun" | "time";

export interface Brightness {
  mode: BrightnessMode;
  minimum: number;
  maximum: number;
  sensor: string | null;
  dark_lux: number;
  bright_lux: number;
  low_elevation: number;
  high_elevation: number;
  day_start: string;
  night_start: string;
  hysteresis: number;
  night_off: boolean;
}

export interface Navigation {
  previous: number | null;
  next: number | null;
}

export interface General {
  inactivity_timeout: number;
  brightness: Brightness;
  navigation: Navigation;
  notifications: NotificationRule[]; // highest priority first
}

export type ConditionKind = "on" | "equals" | "above" | "below" | "template";

export interface Condition {
  kind: ConditionKind;
  entity?: string;
  attribute?: string;
  value?: string | number | null;
  template?: string;
}

export type TriggerKind = ConditionKind | "update" | "notification";

/** A notification rule's trigger: a condition, any update available, or any HA persistent notification. */
export interface Trigger extends Omit<Condition, "kind"> {
  kind: TriggerKind;
}

export interface NotificationRule {
  id: string;
  trigger: Trigger;
  color: string; // "#RRGGBB"
  sides: ("front" | "wall")[];
  buttons: number[]; // none: every button
  clear: "auto" | "press";
  text: string;
}

export interface PressAction {
  kind: "none" | "toggle" | "run" | "page";
  entity?: string;
  page?: number;
}

export interface Indicator {
  button: number;
  condition: Condition | null;
  color: string; // "#RRGGBB"
  sides: ("front" | "wall")[];
  off_color: string | null;
  label: string;
  label_entity: string;
  label_attribute: string;
  action: PressAction;
}

export interface HomeSettings {
  widgets: HomeWidget[];
  indicators: Indicator[];
}

export interface ThermostatButtons {
  up: number | null;
  down: number | null;
  power: number | null;
  mode: number | null;
}

export interface ThermostatSettings {
  entity: string;
  step: number;
  window_sensors: string[];
  vacation_presets: string[];
  pm25_entity: string;
  co2_entity: string;
  buttons: ThermostatButtons;
}

export interface WeatherSettings {
  entity: string;
  temperature_entity: string;
  rain_threshold: number;
}

export type LightButtonKind = "scenes" | "light" | "dim_up" | "dim_down";

export interface LightButton {
  button: number;
  kind: LightButtonKind;
  entity: string;
  scenes: string[];
  label: string;
  color: string; // "#RRGGBB"
}

export interface LightsSettings {
  dim_entity: string;
  dim_step: number;
  buttons: LightButton[];
}

export type PageType = "thermostat" | "weather" | "lights";

export type FeaturePage =
  | { id: string; type: "thermostat"; config: ThermostatSettings }
  | { id: string; type: "weather"; config: WeatherSettings }
  | { id: string; type: "lights"; config: LightsSettings };

/** The draft as `settings/get` returns it; sections not edited here round-trip. */
export interface Settings {
  general: General;
  home?: HomeSettings;
  pages?: FeaturePage[];
  [section: string]: unknown;
}

export interface Problem {
  code: string;
  ref: string;
}

export interface DeviceStatus {
  state: string;
  online: boolean;
  revision: number;
  applied_revision: number | null;
  problems: Problem[];
  warnings: Problem[]; // from the device as it runs, e.g. a failing template; they do not block Apply
}
