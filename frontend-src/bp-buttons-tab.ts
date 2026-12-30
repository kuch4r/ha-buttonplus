import { LitElement, css, html, nothing } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { live } from "lit/directives/live.js";
import { attributeField, conditionFields, entityField, textField, type EntityContext } from "./fields";
import { num, str } from "./form";
import {
  ACTION_KINDS,
  CONDITION_KINDS,
  actionOfKind,
  addIndicator,
  buttonSummary,
  conditionOfKind,
  defaultCondition,
  indicatorOn,
  patchIndicator,
  removeIndicator,
  withSide,
} from "./indicators";
import type { Condition, ConditionKind, Indicator, PressAction, Settings, HomeAssistant } from "./types";

/** Domains with a `toggle` service, which `homeassistant.toggle` calls; locks have none. */
const TOGGLEABLE = [
  "automation",
  "climate",
  "cover",
  "fan",
  "group",
  "humidifier",
  "input_boolean",
  "light",
  "media_player",
  "remote",
  "script",
  "siren",
  "switch",
  "valve",
];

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
    hass: { attribute: false },
    disabled: { type: Boolean },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare navigation: number[];
  declare selected?: number;
  declare entities: string[];
  declare hass?: HomeAssistant;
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
    if (!i.condition) return;
    this._patch(i, { condition: { ...i.condition, ...patch } });
  }

  private _action(i: Indicator, patch: Partial<PressAction>): void {
    this._patch(i, { action: { ...i.action, ...patch } });
  }

  private get _ctx(): EntityContext {
    return { hass: this.hass, entities: this.entities, disabled: this.disabled };
  }

  private _input(
    name: string,
    label: string,
    value: string,
    change: (value: string) => void,
    opts: { list?: string; placeholder?: string } = {},
  ) {
    return textField(name, label, value, change, { ...opts, disabled: this.disabled });
  }

  private _actionFields(i: Indicator) {
    const a = i.action;
    if (a.kind === "toggle")
      return entityField(
        "action_entity",
        "Entity to toggle",
        a.entity ?? "",
        (v) => this._action(i, { entity: v }),
        this._ctx,
        {
          domains: TOGGLEABLE,
          placeholder: i.condition ? "The condition's entity" : "light.living",
        },
      );
    if (a.kind === "run")
      return entityField(
        "action_entity",
        "Script or scene",
        a.entity ?? "",
        (v) => this._action(i, { entity: v }),
        this._ctx,
        {
          domains: ["script", "scene"],
        },
      );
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

  private _statusSection(i: Indicator) {
    const cond = i.condition;
    return html`<h4 class="section">Status display</h4>
      <label class="check wide"
        ><input
          type="checkbox"
          name="show_status"
          .checked=${live(cond !== null)}
          ?disabled=${this.disabled}
          @change=${(e: Event) => {
            if (checked(e)) {
              this._patch(i, { condition: defaultCondition() });
              return;
            }
            const patch: Partial<Indicator> = { condition: null };
            const condEntity = i.condition?.entity;
            if (
              i.action.kind === "toggle" &&
              !i.action.entity &&
              condEntity &&
              TOGGLEABLE.includes(condEntity.split(".")[0])
            ) {
              patch.action = { ...i.action, entity: condEntity };
            }
            this._patch(i, patch);
          }}
        />Show status on LED</label
      >
      ${cond
        ? html`<label
              >Lights when
              <select
                name="kind"
                ?disabled=${this.disabled}
                @change=${(e: Event) => this._patch(i, { condition: conditionOfKind(cond, str(e) as ConditionKind) })}
              >
                ${CONDITION_KINDS.map(
                  ([k, name]) => html`<option value=${k} .selected=${cond.kind === k}>${name}</option>`,
                )}
              </select></label
            >
            ${conditionFields(cond, this._ctx, (patch) => this._condition(i, patch))}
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
            )}`
        : nothing}`;
  }

  private _indicator(i: Indicator) {
    return html`<h4 class="section">Label</h4>
      ${this._input("label", "Label", i.label, (v) => this._patch(i, { label: v }))}
      ${entityField(
        "label_entity",
        "Label from entity",
        i.label_entity,
        (v) => this._patch(i, { label_entity: v }),
        this._ctx,
        {
          placeholder: "Static label",
        },
      )}
      ${i.label_entity
        ? attributeField(
            "label_attribute",
            "Label shows",
            i.label_entity,
            i.label_attribute,
            (v) => this._patch(i, { label_attribute: v }),
            this._ctx,
          )
        : nothing}
      ${this._statusSection(i)}
      <h4 class="section">Action</h4>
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
        Clear button
      </button>`;
  }

  private _inspector(position: number) {
    const indicator = indicatorOn(this.settings!, position);
    const nav = this.navigation.includes(position);
    const note = !this.buttons.includes(position)
      ? "This button is not on the device: remove its configuration."
      : nav
        ? indicator
          ? "This button pages back or forward: remove its configuration."
          : "This button pages back or forward."
        : undefined;
    let body;
    if (indicator) body = this._indicator(indicator);
    else if (nav) body = nothing;
    else
      body = html`<button
          class="add"
          ?disabled=${this.disabled}
          @click=${() => this._emit(addIndicator(this.settings!, position, { withStatus: true }))}
        >
          Add status
        </button>
        <button
          class="add-action"
          ?disabled=${this.disabled}
          @click=${() => this._emit(addIndicator(this.settings!, position, { withStatus: false }))}
        >
          Add action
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
    return buttonSummary(indicator);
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
    .note,
    h4.section {
      grid-column: 1 / -1;
    }
    h4.section {
      margin: 4px 0 0;
      font-size: 13px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--secondary-text-color, #666);
      border-top: 1px solid var(--divider-color, #e0e0e0);
      padding-top: 8px;
    }
    h4.section:first-of-type {
      border-top: none;
      padding-top: 0;
      margin-top: 0;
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
