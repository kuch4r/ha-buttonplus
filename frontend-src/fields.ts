import { html, nothing } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { num } from "./form";
import { hasEntityPicker } from "./ha-elements";
import type { Condition, HomeAssistant, Trigger } from "./types";

/** What an entity or attribute field needs from HA: the picker's `hass`, and the entity ids for the fallback. */
export interface EntityContext {
  hass?: HomeAssistant;
  entities: string[];
  disabled: boolean;
}

export interface EntityFieldOptions {
  /** Only these domains are offered; any entity id can still be typed. */
  domains?: string[];
  /** Only entities with one of these device classes, e.g. illuminance sensors. */
  deviceClasses?: string[];
  placeholder?: string;
}

/** HA's searchable entity picker (names, areas, domain filter); a plain input with suggestions until it loads. */
export function entityField(
  name: string,
  label: string,
  value: string,
  change: (value: string) => void,
  ctx: EntityContext,
  opts: EntityFieldOptions = {},
) {
  if (ctx.hass && hasEntityPicker())
    return html`<div class="picker">
      <ha-entity-picker
        name=${name}
        .hass=${ctx.hass}
        .value=${value}
        .label=${label}
        .placeholder=${opts.placeholder}
        .includeDomains=${opts.domains}
        .includeDeviceClasses=${opts.deviceClasses}
        .disabled=${ctx.disabled}
        allow-custom-entity
        @value-changed=${(e: CustomEvent<{ value?: string }>) => {
          e.stopPropagation();
          change((e.detail.value ?? "").trim());
        }}
      ></ha-entity-picker>
    </div>`;
  const suggestions = ctx.entities.filter(
    (id) =>
      (!opts.domains || opts.domains.includes(id.split(".")[0])) &&
      (!opts.deviceClasses ||
        opts.deviceClasses.includes(String(ctx.hass?.states?.[id]?.attributes.device_class ?? ""))),
  );
  const list = `${name}-entities`;
  return html`${textField(name, label, value, change, {
      list,
      placeholder: opts.placeholder,
      trim: true,
      disabled: ctx.disabled,
    })} <datalist id=${list}>${[...suggestions].sort().map((id) => html`<option value=${id}></option>`)}</datalist>`;
}

const words = (key: string): string => {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
};

const shown = (value: unknown): string => {
  const text = typeof value === "object" && value !== null ? JSON.stringify(value) : String(value);
  return text.length > 30 ? `${text.slice(0, 29)}…` : text;
};

/** The entity's state or one of its attributes, picked from what the entity has now, with current values. */
export function attributeField(
  name: string,
  label: string,
  entityId: string,
  value: string,
  change: (value: string) => void,
  ctx: EntityContext,
) {
  const entity = ctx.hass?.states?.[entityId];
  const unit = entity?.attributes.unit_of_measurement;
  const keys = Object.keys(entity?.attributes ?? {}).sort();
  const options: [string, string][] = [
    ["", entity ? `State (now ${shown(entity.state)}${unit ? ` ${unit}` : ""})` : "State"],
    ...keys.map((k): [string, string] => [k, `${words(k)} (now ${shown(entity!.attributes[k])})`]),
  ];
  if (value && !keys.includes(value))
    options.push([value, entity ? `${words(value)} (not on this entity now)` : words(value)]);
  // Keyed: a fresh select picks the `selected` option, also when the saved value changes underneath it.
  return keyed(
    `${entityId}|${value}`,
    html`<label
      >${label}
      <select
        name=${name}
        ?disabled=${ctx.disabled}
        @change=${(e: Event) => change((e.target as HTMLSelectElement).value)}
      >
        ${options.map(([k, text]) => html`<option value=${k} ?selected=${k === value}>${text}</option>`)}
      </select></label
    >`,
  );
}

export interface FieldOptions {
  list?: string;
  placeholder?: string;
  /** Entity ids and attribute names: the trimmed value is written back, so the field shows what is saved. */
  trim?: boolean;
  disabled?: boolean;
}

export const textField = (
  name: string,
  label: string,
  value: string,
  change: (value: string) => void,
  opts: FieldOptions = {},
) =>
  html`<label
    >${label}
    <input
      name=${name}
      list=${opts.list ?? nothing}
      placeholder=${opts.placeholder ?? nothing}
      .value=${value}
      ?disabled=${opts.disabled ?? false}
      @change=${(e: Event) => {
        const input = e.target as HTMLInputElement;
        if (opts.trim) input.value = input.value.trim();
        change(input.value);
      }}
  /></label>`;

/** The fields of a condition or trigger kind: entity and attribute, the compared value, or the template. */
export function conditionFields(c: Trigger, ctx: EntityContext, patch: (patch: Partial<Condition>) => void) {
  const disabled = ctx.disabled;
  if (c.kind === "update" || c.kind === "notification") return nothing;
  if (c.kind === "template")
    return html`<label class="wide"
      >Template
      <textarea
        name="template"
        rows="3"
        .value=${c.template ?? ""}
        ?disabled=${disabled}
        @change=${(e: Event) => patch({ template: (e.target as HTMLTextAreaElement).value })}
      ></textarea>
    </label>`;
  const entity = entityField("entity", "Entity", c.entity ?? "", (v) => patch({ entity: v }), ctx);
  const attribute = attributeField(
    "attribute",
    "Compare",
    c.entity ?? "",
    c.attribute ?? "",
    (v) => patch({ attribute: v }),
    ctx,
  );
  if (c.kind === "on") return html`${entity} ${attribute}`;
  if (c.kind === "equals")
    return html`${entity} ${attribute}
    ${textField("value", "Value", typeof c.value === "string" ? c.value : "", (v) => patch({ value: v }), { disabled })}`;
  return html`${entity} ${attribute}
    <label
      >Number
      <input
        type="number"
        name="value"
        step="any"
        .value=${typeof c.value === "number" && !Number.isNaN(c.value) ? String(c.value) : ""}
        ?disabled=${disabled}
        @change=${(e: Event) => patch({ value: num(e) })}
    /></label>`;
}
