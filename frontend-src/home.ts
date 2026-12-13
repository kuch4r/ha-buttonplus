import starters from "./starter-layouts.json";
import { STEP, height, overlaps, type HomeWidget } from "./home-geometry";
import type { HomeSettings, Settings } from "./types";

/** Draft edits of the Home widgets. Every helper returns a new settings object. */

export type WidgetSource =
  "clock" | "entity" | "weather" | "template" | "notification";

export const SOURCES: [WidgetSource, string][] = [
  ["clock", "Clock"],
  ["entity", "Entity value"],
  ["weather", "Weather"],
  ["template", "Template"],
  ["notification", "Notification text"],
];

export const WEATHER_SHOWS: ["condition" | "forecast", string][] = [
  ["condition", "Condition now"],
  ["forecast", "Next 12 h: max temperature, rain, wind"],
];

export interface StarterLayout {
  id: string;
  name: string;
  widgets: HomeWidget[];
}

/** Also checked against the backend's validation in tests/core/test_starter_layouts.py. */
export const STARTER_LAYOUTS = starters as StarterLayout[];

const NEW_SIZE = { width: 50, fontsize: 2 };

const home = (settings: Settings): HomeSettings =>
  settings.home ?? { widgets: [], indicators: [] };

export const withWidgets = (
  settings: Settings,
  widgets: HomeWidget[],
): Settings => ({
  ...settings,
  home: { ...home(settings), widgets },
});

const mapWidget = (
  settings: Settings,
  id: string,
  change: (w: HomeWidget) => HomeWidget,
): Settings =>
  withWidgets(
    settings,
    home(settings).widgets.map((w) => (w.id === id ? change(w) : w)),
  );

export const patchWidget = (
  settings: Settings,
  id: string,
  patch: Partial<HomeWidget>,
): Settings => mapWidget(settings, id, (w) => ({ ...w, ...patch }));

/** An empty value removes the option, so the backend default applies. */
export const withOption = (
  settings: Settings,
  id: string,
  key: string,
  value: unknown,
): Settings =>
  mapWidget(settings, id, (w) => {
    const { [key]: _, ...rest } = w.options;
    return {
      ...w,
      options:
        value === "" || value === undefined ? rest : { ...rest, [key]: value },
    };
  });

/** A new source keeps the geometry and the label; other options belong to the old source. */
export const withSource = (
  settings: Settings,
  id: string,
  source: WidgetSource,
): Settings =>
  mapWidget(settings, id, (w) => ({
    ...w,
    source,
    options:
      typeof w.options.label === "string" ? { label: w.options.label } : {},
  }));

export const removeWidget = (settings: Settings, id: string): Settings =>
  withWidgets(
    settings,
    home(settings).widgets.filter((w) => w.id !== id),
  );

export function uniqueId(base: string, taken: readonly string[]): string {
  if (!taken.includes(base)) return base;
  let n = 2;
  while (taken.includes(`${base}_${n}`)) n++;
  return `${base}_${n}`;
}

/** The first free place, top to bottom then left to right, on the 5 % grid. */
export function freeSpot(
  widgets: readonly HomeWidget[],
  width: number,
  fontsize: number,
): { x: number; y: number } | undefined {
  for (let y = 0; y + height(fontsize) <= 100; y += STEP) {
    for (let x = 0; x + width <= 100; x += STEP) {
      const box = { x, y, width, fontsize };
      if (!widgets.some((w) => overlaps(box, w))) return { x, y };
    }
  }
  return undefined;
}

/** Adds a widget in the first free place, or at the top left (flagged as overlapping) when full. */
export function addWidget(
  settings: Settings,
  source: WidgetSource,
): { settings: Settings; id: string } {
  const widgets = home(settings).widgets;
  const id = uniqueId(
    source,
    widgets.map((w) => w.id),
  );
  const { x, y } = freeSpot(widgets, NEW_SIZE.width, NEW_SIZE.fontsize) ?? {
    x: 0,
    y: 0,
  };
  const widget: HomeWidget = {
    id,
    source,
    x,
    y,
    ...NEW_SIZE,
    align: "center",
    options: {},
  };
  return { settings: withWidgets(settings, [...widgets, widget]), id };
}

/** Replaces the widgets; indicators stay. */
export const withStarter = (
  settings: Settings,
  layout: StarterLayout,
): Settings => withWidgets(settings, structuredClone(layout.widgets));
