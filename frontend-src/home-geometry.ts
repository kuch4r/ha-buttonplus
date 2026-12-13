import type { PageModel } from "./types";

/**
 * Interaction geometry for the Home editor: snap, move, resize and overlap hints.
 * Positions and widths are percent of the screen. The backend stays authoritative:
 * it reports `widget_overflow` and `widget_overlap` with the same height rule.
 */

export const STEP = 5;

export interface Box {
  x: number;
  y: number;
  width: number;
  fontsize: number;
}

export interface HomeWidget extends Box {
  id: string;
  source: string;
  align: "left" | "center" | "right";
  options: Record<string, unknown>;
}

/** Assumed like the backend: 10 % of the screen height per font size step. */
export const height = (fontsize: number): number => fontsize * 10;

export const snap = (value: number, step = STEP): number => Math.round(value / step) * step;

const clamp = (value: number, low: number, high: number): number => Math.min(Math.max(value, low), high);

/** Moved by `dx`/`dy` percent, snapped, and kept on the screen as far as it fits. */
export function move<T extends Box>(box: T, dx: number, dy: number): T {
  return {
    ...box,
    x: clamp(snap(box.x + dx), 0, Math.max(0, 100 - box.width)),
    y: clamp(snap(box.y + dy), 0, Math.max(0, 100 - height(box.fontsize))),
  };
}

/** Width changed by `dw` percent from the right edge, snapped, at least one step, inside the screen. */
export function resize<T extends Box>(box: T, dw: number): T {
  return { ...box, width: clamp(snap(box.width + dw), STEP, Math.max(STEP, 100 - box.x)) };
}

export const overflows = (box: Box): boolean => box.x + box.width > 100 || box.y + height(box.fontsize) > 100;

export const overlaps = (a: Box, b: Box): boolean =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + height(b.fontsize) && b.y < a.y + height(a.fontsize);

/** Ids of every widget that overlaps another, to highlight both while dragging. */
export function overlapping(widgets: readonly (Box & { id: string })[]): Set<string> {
  const ids = new Set<string>();
  widgets.forEach((a, i) =>
    widgets.slice(i + 1).forEach((b) => {
      if (overlaps(a, b)) ids.add(a.id).add(b.id);
    }),
  );
  return ids;
}

/** A pointer movement in pixels as percent of the screen's size. */
export const toPercent = (pixels: number, size: number): number => (size > 0 ? (pixels / size) * 100 : 0);

const HOME = "home/";

/** The Home widget a preview item draws, by its slot; undefined for other pages' items. */
export const widgetId = (slot: string): string | undefined =>
  slot.startsWith(HOME) ? slot.slice(HOME.length) : undefined;

/** The model with Home items placed where the draft has them, before the draft is applied. */
export function withDraftGeometry(model: PageModel, widgets: readonly HomeWidget[]): PageModel {
  const byId = new Map(widgets.map((w) => [w.id, w]));
  return {
    ...model,
    items: model.items.map((item) => {
      const id = widgetId(item.slot);
      const widget = id === undefined ? undefined : byId.get(id);
      if (!widget) return item;
      // The spaces that centre the value fit the saved width; a resized box drops them until Apply.
      const value = widget.width === item.width ? item.value : item.value.trimStart();
      return { ...item, x: widget.x, y: widget.y, width: widget.width, value };
    }),
  };
}
