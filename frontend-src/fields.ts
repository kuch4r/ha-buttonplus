import { html, nothing } from "lit";
import { num } from "./form";
import type { Condition, Trigger } from "./types";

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
export function conditionFields(c: Trigger, disabled: boolean, patch: (patch: Partial<Condition>) => void) {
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
  const entity = textField("entity", "Entity", c.entity ?? "", (v) => patch({ entity: v }), {
    list: "entities",
    trim: true,
    disabled,
  });
  const attribute = textField("attribute", "Attribute", c.attribute ?? "", (v) => patch({ attribute: v }), {
    placeholder: "The state",
    trim: true,
    disabled,
  });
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
