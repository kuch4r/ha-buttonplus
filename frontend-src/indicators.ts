import type { Condition, ConditionKind, Indicator, Navigation, PressAction, Settings } from "./types";

/** Draft edits of the Home button indicators. Every helper returns a new settings object. */

export const CONDITION_KINDS: [ConditionKind, string][] = [
  ["on", "Is on"],
  ["equals", "Equals"],
  ["above", "Is above"],
  ["below", "Is below"],
  ["template", "Template is true"],
];

export const ACTION_KINDS: [PressAction["kind"], string][] = [
  ["none", "Nothing"],
  ["toggle", "Toggle an entity"],
  ["run", "Run a script or scene"],
  ["page", "Jump to a page"],
];

const DISPLAY = 3;

/** The positions paging back and forward, as the backend picks them: the configured pair, else the screen buttons. */
export function navPositions(connectors: number[], nav: Navigation): number[] {
  const present = (p: number | null) => p !== null && connectors[Math.ceil(p / 2) - 1] > 0;
  if (nav.previous !== null && nav.next !== null && present(nav.previous) && present(nav.next))
    return [nav.previous, nav.next];
  const display = connectors.indexOf(DISPLAY);
  return display < 0 ? [] : [2 * display + 1, 2 * display + 2];
}

const indicators = (settings: Settings): Indicator[] => settings.home?.indicators ?? [];

const withIndicators = (settings: Settings, list: Indicator[]): Settings => ({
  ...settings,
  home: { widgets: settings.home?.widgets ?? [], ...settings.home, indicators: list },
});

export const indicatorOn = (settings: Settings, button: number): Indicator | undefined =>
  indicators(settings).find((i) => i.button === button);

export const defaultCondition = (): Condition => ({ kind: "on", entity: "", attribute: "" });

export const addIndicator = (
  settings: Settings,
  button: number,
  opts: { withStatus?: boolean } = {},
): Settings =>
  withIndicators(settings, [
    ...indicators(settings),
    {
      button,
      condition: opts.withStatus === false ? null : defaultCondition(),
      color: "#FF8000",
      sides: ["front", "wall"],
      off_color: null,
      label: "",
      label_entity: "",
      label_attribute: "",
      action: { kind: "none" },
    },
  ]);

export function buttonSummary(indicator: Indicator): string {
  const status = indicator.condition
    ? indicator.condition.entity || (indicator.condition.kind === "template" ? "template" : "status")
    : "";
  const a = indicator.action;
  const action =
    a.kind === "none"
      ? ""
      : a.kind === "page"
        ? `page ${a.page ?? 1}`
        : a.entity || a.kind;
  if (status && action) {
    if (a.kind === "toggle" && (!a.entity || a.entity === indicator.condition?.entity)) return status;
    return `${status} / ${action}`;
  }
  return status || action || indicator.label || indicator.label_entity || "button";
}

export const patchIndicator = (settings: Settings, button: number, patch: Partial<Indicator>): Settings =>
  withIndicators(
    settings,
    indicators(settings).map((i) => (i.button === button ? { ...i, ...patch } : i)),
  );

export const removeIndicator = (settings: Settings, button: number): Settings =>
  withIndicators(
    settings,
    indicators(settings).filter((i) => i.button !== button),
  );

/** A new kind keeps the entity and attribute, and a value of the right type. */
export function conditionOfKind(old: Condition, kind: ConditionKind): Condition {
  if (kind === "template") return { kind, template: old.template ?? "" };
  const base = { kind, entity: old.entity ?? "", attribute: old.attribute ?? "" };
  if (kind === "on") return base;
  if (kind === "equals") return { ...base, value: typeof old.value === "string" ? old.value : "" };
  return { ...base, value: typeof old.value === "number" ? old.value : NaN };
}

export function actionOfKind(kind: PressAction["kind"]): PressAction {
  if (kind === "page") return { kind, page: 1 };
  return kind === "none" ? { kind } : { kind, entity: "" };
}

/** At least one side stays lit: unticking the last one is ignored. */
export function withSide(sides: Indicator["sides"], side: "front" | "wall", on: boolean): Indicator["sides"] {
  const next = (["front", "wall"] as const).filter((s) => (s === side ? on : sides.includes(s)));
  return next.length ? next : sides;
}
