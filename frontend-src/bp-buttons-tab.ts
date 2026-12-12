import { LitElement, css, html, nothing } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { live } from "lit/directives/live.js";
import { num, str } from "./form";
import {
  ACTION_KINDS,
  CONDITION_KINDS,
  actionOfKind,
  addIndicator,
  conditionOfKind,
  indicatorOn,
  patchIndicator,
  removeIndicator,
  withSide,
} from "./indicators";
import type { Condition, ConditionKind, Indicator, PressAction, Settings } from "./types";

/** Entity ids and attribute names; label and compared text stay as typed. */
const TRIMMED = new Set(["entity", "attribute", "action_entity", "label_entity", "label_attribute"]);

const checked = (e: Event): boolean => (e.target as HTMLInputElement).checked;

/**
 * Home buttons: the layout's buttons, and an inspector for the selected button's indicator.
 * Emits `settings-changed` with the whole new settings, and `button-selected` with `{ position }`.
 */
export class BpButtonsTab extends LitElement {
  static properties = {
    settings: { attribute: false },
    buttons: { attribute: false },
    navigation: { attribute: false },
    selected: { attribute: false },
    entities: { attribute: false },
    disabled: { type: Boolean },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare navigation: number[];
  declare selected?: number;
  declare entities: string[];
  declare disabled: boolean;

  constructor() {
    super();
    this.buttons = [];
    this.navigation = [];
    this.entities = [];
    this.disabled = false;
  }

  private _emit(settings: Settings): void {
    this.dispatchEvent(new CustomEvent("settings-changed", { detail: { settings }, bubbles: true, composed: true }));
  }

  private _select(position: number): void {
    this.dispatchEvent(new CustomEvent("button-selected", { detail: { position }, bubbles: true, composed: true }));
  }

  private _patch(i: Indicator, patch: Partial<Indicator>): void {
    this._emit(patchIndicator(this.settings!, i.button, patch));
  }

  private _condition(i: Indicator, patch: Partial<Condition>): void {
    this._patch(i, { condition: { ...i.condition, ...patch } });
  }

  private _action(i: Indicator, patch: Partial<PressAction>): void {
    this._patch(i, { action: { ...i.action, ...patch } });
  }

  private _input(
    name: string,
    label: string,
    value: string,
    change: (value: string) => void,
    opts: { list?: string; placeholder?: string } = {},
  ) {
    return html`<label
      >${label}
      <input
        name=${name}
        list=${opts.list ?? nothing}
        placeholder=${opts.placeholder ?? nothing}
        .value=${value}
        ?disabled=${this.disabled}
        @change=${(e: Event) => {
          const input = e.target as HTMLInputElement;
          if (TRIMMED.has(name)) input.value = input.value.trim();
          change(input.value);
        }}
    /></label>`;
  }

  private _conditionFields(i: Indicator) {
    const c = i.condition;
    if (c.kind === "template")
      return html`<label class="wide"
        >Template
        <textarea
          name="template"
          rows="3"
          .value=${c.template ?? ""}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._condition(i, { template: (e.target as HTMLTextAreaElement).value })}
        ></textarea>
      </label>`;
    const entity = this._input("entity", "Entity", c.entity ?? "", (v) => this._condition(i, { entity: v }), {
      list: "entities",
    });
    const attribute = this._input(
      "attribute",
      "Attribute",
      c.attribute ?? "",
      (v) => this._condition(i, { attribute: v }),
      { placeholder: "The state" },
    );
    if (c.kind === "on") return html`${entity} ${attribute}`;
    if (c.kind === "equals")
      return html`${entity} ${attribute}
      ${this._input("value", "Value", typeof c.value === "string" ? c.value : "", (v) =>
        this._condition(i, { value: v }),
      )}`;
    return html`${entity} ${attribute}
      <label
        >Number
        <input
          type="number"
          name="value"
          step="any"
          .value=${typeof c.value === "number" && !Number.isNaN(c.value) ? String(c.value) : ""}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._condition(i, { value: num(e) })}
      /></label>`;
  }

  private _actionFields(i: Indicator) {
    const a = i.action;
    if (a.kind === "toggle")
      return this._input("action_entity", "Entity to toggle", a.entity ?? "", (v) => this._action(i, { entity: v }), {
        list: "entities",
        placeholder: "The condition's entity",
      });
    if (a.kind === "run")
      return this._input("action_entity", "Script or scene", a.entity ?? "", (v) => this._action(i, { entity: v }), {
        list: "runnable",
      });
    if (a.kind === "page")
      return html`<label
        >Page
        <input
          type="number"
          name="page"
          min="1"
          .value=${String(a.page ?? 1)}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._action(i, { page: num(e) })}
      /></label>`;
    return nothing;
  }

  private _indicator(i: Indicator) {
    return html`<label
        >Lights when
        <select
          name="kind"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(i, { condition: conditionOfKind(i.condition, str(e) as ConditionKind) })}
        >
          ${CONDITION_KINDS.map(
            ([k, name]) => html`<option value=${k} .selected=${i.condition.kind === k}>${name}</option>`,
          )}
        </select></label
      >
      ${this._conditionFields(i)}
      <label
        >Colour
        <input
          type="color"
          name="color"
          .value=${i.color.toLowerCase()}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(i, { color: str(e).toUpperCase() })}
      /></label>
      <label class="check"
        ><input
          type="checkbox"
          name="off"
          .checked=${live(i.off_color !== null)}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(i, { off_color: checked(e) ? "#202020" : null })}
        />Colour while off</label
      >
      ${i.off_color !== null
        ? html`<label
            >Off colour
            <input
              type="color"
              name="off_color"
              .value=${i.off_color.toLowerCase()}
              ?disabled=${this.disabled}
              @change=${(e: Event) => this._patch(i, { off_color: str(e).toUpperCase() })}
          /></label>`
        : nothing}
      ${(["front", "wall"] as const).map(
        (side) =>
          html`<label class="check"
            ><input
              type="checkbox"
              name=${side}
              .checked=${live(i.sides.includes(side))}
              ?disabled=${this.disabled}
              @change=${(e: Event) => this._patch(i, { sides: withSide(i.sides, side, checked(e)) })}
            />${side === "front" ? "Front LED" : "Wall LED"}</label
          >`,
      )}
      ${this._input("label", "Label", i.label, (v) => this._patch(i, { label: v }))}
      ${this._input("label_entity", "Label from entity", i.label_entity, (v) => this._patch(i, { label_entity: v }), {
        list: "entities",
        placeholder: "Static label",
      })}
      ${i.label_entity
        ? this._input(
            "label_attribute",
            "Label attribute",
            i.label_attribute,
            (v) => this._patch(i, { label_attribute: v }),
            { placeholder: "The state" },
          )
        : nothing}
      <label
        >On press
        <select
          name="action"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(i, { action: actionOfKind(str(e) as PressAction["kind"]) })}
        >
          ${ACTION_KINDS.map(([k, name]) => html`<option value=${k} .selected=${i.action.kind === k}>${name}</option>`)}
        </select></label
      >
      ${this._actionFields(i)}
      <button
        class="remove"
        ?disabled=${this.disabled}
        @click=${() => this._emit(removeIndicator(this.settings!, i.button))}
      >
        Remove indicator
      </button>`;
  }

  private _inspector(position: number) {
    const indicator = indicatorOn(this.settings!, position);
    const nav = this.navigation.includes(position);
    const note = !this.buttons.includes(position)
      ? "This button is not on the device: remove its indicator."
      : nav
        ? indicator
          ? "This button pages back or forward: remove its indicator."
          : "This button pages back or forward."
        : undefined;
    let body;
    if (indicator) body = this._indicator(indicator);
    else if (nav) body = nothing;
    else
      body = html`<button
        class="add"
        ?disabled=${this.disabled}
        @click=${() => this._emit(addIndicator(this.settings!, position))}
      >
        Add an indicator
      </button>`;
    return html`<fieldset class="inspector">
      <legend>Button ${position}</legend>
      ${note ? html`<p class="note">${note}</p>` : nothing} ${body}
    </fieldset>`;
  }

  private _summary(position: number): string {
    if (!this.buttons.includes(position)) return "not on the device";
    if (this.navigation.includes(position)) return "navigation";
    const indicator = indicatorOn(this.settings!, position);
    if (!indicator) return "free";
    return indicator.condition.entity || (indicator.condition.kind === "template" ? "template" : "indicator");
  }

  render() {
    if (!this.settings?.home) return nothing;
    // Saved indicators on buttons the layout lost stay listed, so they can be removed.
    const saved = this.settings.home.indicators.map((i) => i.button);
    const positions = [...new Set([...this.buttons, ...saved])].sort((a, b) => a - b);
    const selected = this.selected !== undefined && positions.includes(this.selected) ? this.selected : undefined;
    return html`
      <fieldset>
        <legend>Buttons</legend>
        <ul class="buttons">
          ${positions.map(
            (p) =>
              html`<li>
                <button
                  class="button"
                  data-position=${p}
                  aria-pressed=${p === selected ? "true" : "false"}
                  @click=${() => this._select(p)}
                >
                  ${p} · ${this._summary(p)}
                </button>
              </li>`,
          )}
        </ul>
      </fieldset>
      ${selected !== undefined ? keyed(selected, this._inspector(selected)) : nothing}
      <datalist id="entities">${this.entities.map((e) => html`<option value=${e}></option>`)}</datalist>
      <datalist id="runnable">
        ${this.entities
          .filter((e) => e.startsWith("script.") || e.startsWith("scene."))
          .map((e) => html`<option value=${e}></option>`)}
      </datalist>
    `;
  }

  static styles = css`
    fieldset {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
      gap: 12px;
      border: 1px solid var(--divider-color, #ccc);
      border-radius: 8px;
      margin: 0 0 16px;
      padding: 12px 16px 16px;
    }
    legend {
      font-weight: 500;
      padding: 0 4px;
    }
    label {
      display: flex;
      flex-direction: column;
      gap: 4px;
      font-size: 14px;
    }
    label.check {
      flex-direction: row;
      align-items: center;
    }
    label.wide,
    .buttons,
    .note {
      grid-column: 1 / -1;
    }
    .note {
      margin: 0;
    }
    .buttons {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      list-style: none;
      margin: 0;
      padding: 0;
    }
    input,
    select,
    textarea,
    button {
      font: inherit;
      padding: 6px;
      color: var(--primary-text-color);
      background: var(--card-background-color, transparent);
      border: 1px solid var(--divider-color, #ccc);
      border-radius: 4px;
    }
    input[type="color"] {
      padding: 2px;
      height: 36px;
    }
    button {
      cursor: pointer;
    }
    button[aria-pressed="true"] {
      border-color: var(--primary-color, #03a9f4);
      outline: 1px solid var(--primary-color, #03a9f4);
    }
    button:disabled {
      opacity: 0.5;
      cursor: default;
    }
    .remove {
      color: var(--error-color, #db4437);
      align-self: end;
    }
  `;
}

if (!customElements.get("bp-buttons-tab")) customElements.define("bp-buttons-tab", BpButtonsTab);
