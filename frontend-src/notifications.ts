import { withGeneral } from "./general";
import { CONDITION_KINDS, conditionOfKind } from "./indicators";
import type { Condition, ConditionKind, NotificationRule, Settings, Trigger, TriggerKind } from "./types";

/** Draft edits of the notification rules, listed highest priority first. Every helper returns new settings. */

export const TRIGGER_KINDS: [TriggerKind, string][] = [
  ...CONDITION_KINDS,
  ["update", "Any update is available"],
  ["notification", "An HA notification exists"],
];

export const CLEARING: [NotificationRule["clear"], string][] = [
  ["auto", "When the trigger ends"],
  ["press", "On a button press"],
];

const rules = (settings: Settings): NotificationRule[] => settings.general.notifications ?? [];

const withRules = (settings: Settings, list: NotificationRule[]): Settings =>
  withGeneral(settings, { notifications: list });

export const ruleById = (settings: Settings, id: string): NotificationRule | undefined =>
  rules(settings).find((r) => r.id === id);

/** The first `rule_<n>` no rule uses yet. */
export function newRuleId(list: NotificationRule[]): string {
  const used = new Set(list.map((r) => r.id));
  let n = 1;
  while (used.has(`rule_${n}`)) n++;
  return `rule_${n}`;
}

/** A new rule goes last (lowest priority) and is valid as it is: any update lights the wall LEDs red. */
export function addRule(settings: Settings): Settings {
  const rule: NotificationRule = {
    id: newRuleId(rules(settings)),
    trigger: { kind: "update" },
    color: "#FF0000",
    sides: ["wall"],
    buttons: [],
    clear: "auto",
    text: "",
  };
  return withRules(settings, [...rules(settings), rule]);
}

export const patchRule = (settings: Settings, id: string, patch: Partial<NotificationRule>): Settings =>
  withRules(
    settings,
    rules(settings).map((r) => (r.id === id ? { ...r, ...patch } : r)),
  );

export const removeRule = (settings: Settings, id: string): Settings =>
  withRules(
    settings,
    rules(settings).filter((r) => r.id !== id),
  );

/** Moves a rule up (-1, higher priority) or down (+1); at either end nothing changes. */
export function moveRule(settings: Settings, id: string, delta: -1 | 1): Settings {
  const list = [...rules(settings)];
  const from = list.findIndex((r) => r.id === id);
  const to = from + delta;
  if (from < 0 || to < 0 || to >= list.length) return settings;
  [list[from], list[to]] = [list[to], list[from]];
  return withRules(settings, list);
}

/** Update and notification triggers need nothing else; condition kinds keep what they share. */
export function triggerOfKind(old: Trigger, kind: TriggerKind): Trigger {
  if (kind === "update" || kind === "notification") return { kind };
  return conditionOfKind(old as Condition, kind as ConditionKind);
}

export const withButton = (buttons: number[], position: number, on: boolean): number[] =>
  [...buttons.filter((b) => b !== position), ...(on ? [position] : [])].sort((a, b) => a - b);
