import type { Brightness, DeviceStatus, General, Navigation, Problem, Settings } from "./types";

/** Button positions present on this layout: connector n holds 2n-1 and 2n. */
export const buttonPositions = (connectors: number[]): number[] =>
  connectors.flatMap((type, index) => (type === 0 ? [] : [2 * index + 1, 2 * index + 2]));

export const withGeneral = (settings: Settings, patch: Partial<General>): Settings => ({
  ...settings,
  general: { ...settings.general, ...patch },
});

export const withBrightness = (settings: Settings, patch: Partial<Brightness>): Settings =>
  withGeneral(settings, { brightness: { ...settings.general.brightness, ...patch } });

const partner = (position: number): number => (position % 2 ? position + 1 : position - 1);

/**
 * Previous and next are set together or not at all. Picking one side fills the other with
 * its neighbour on the same module, else the first other button.
 */
export function navigationWith(
  nav: Navigation,
  side: keyof Navigation,
  position: number | null,
  positions: number[],
): Navigation {
  if (position === null) return { previous: null, next: null };
  const other: keyof Navigation = side === "previous" ? "next" : "previous";
  let otherPosition = nav[other];
  if (otherPosition === null || otherPosition === position) {
    otherPosition = positions.includes(partner(position))
      ? partner(position)
      : (positions.find((p) => p !== position) ?? null);
  }
  if (otherPosition === null) return { previous: null, next: null };
  return side === "previous" ? { previous: position, next: otherPosition } : { previous: otherPosition, next: position };
}

const PROBLEMS: Record<string, string> = {
  no_display: "Home has widgets but this device has no display.",
  widget_overflow: "A widget runs off the edge of the screen.",
  widget_overlap: "A widget overlaps another one.",
  undrawable_text: "A widget's label or unit has characters the screen cannot draw.",
  clock_seconds: "A clock shows seconds, but it only updates once a minute.",
  clock_undrawable: "A clock format has characters the screen cannot draw at this font size.",
  forecast_undrawable: "A weather forecast needs %, ° and unit letters, which this font size cannot draw; use size 4 or smaller.",
  too_many_display_items: "Too many screen items; the extra ones are left out.",
  nav_button_missing: "A navigation button is not on this device.",
  indicator_button_missing: "An indicator's button is not on this device.",
  indicator_label_undrawable: "An indicator's button label has characters the button cannot draw.",
  indicator_page_missing: "An indicator jumps to a page that does not exist.",
  indicator_toggle_entity_missing: "An indicator toggles nothing: its condition is a template, so pick an entity to toggle.",
  notification_button_missing: "A notification rule lights a button that is not on this device.",
  notification_text_undrawable: "A notification text has characters the notification line's font cannot draw.",
  indicator_on_navigation: "An indicator is on a navigation button.",
  template_error: "A template fails to render; its widget shows --.",
};

export const problemText = (problem: Problem): string =>
  PROBLEMS[problem.code] ?? `${problem.code} (${problem.ref})`;

export interface StatusSummary {
  level: "ok" | "warning" | "error";
  text: string;
}

export function statusSummary(status: DeviceStatus): StatusSummary {
  if (!status.online) return { level: "error", text: "Offline: the device does not answer." };
  if (status.state === "detached")
    return { level: "warning", text: "Detached after a backup restore: Apply to take the device over again." };
  if (status.state === "applying" || status.state === "verifying")
    return { level: "warning", text: "Applying settings to the device…" };
  if (status.applied_revision !== status.revision)
    return { level: "warning", text: "The saved settings are not on the device yet: Apply them." };
  return { level: "ok", text: "Online and up to date." };
}
