import { LitElement, css, html, nothing } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { live } from "lit/directives/live.js";
import { conditionFields, textField, type EntityContext } from "./fields";
import { str } from "./form";
import { withSide } from "./indicators";
import {
  CLEARING,
  TRIGGER_KINDS,
  addRule,
  moveRule,
  newRuleId,
  patchRule,
  removeRule,
  ruleById,
  triggerOfKind,
  withButton,
} from "./notifications";
import type { Condition, HomeAssistant, NotificationRule, Settings, TriggerKind } from "./types";

const checked = (e: Event): boolean => (e.target as HTMLInputElement).checked;

const triggerSummary = (r: NotificationRule): string =>
  r.trigger.entity || (TRIGGER_KINDS.find(([k]) => k === r.trigger.kind)?.[1] ?? r.trigger.kind);

/**
 * Notification rules, highest priority first: reorder, add and remove them, and edit the selected one.
 * Emits `settings-changed` with the whole new settings.
 */
export class BpNotificationsTab extends LitElement {
  static properties = {
    settings: { attribute: false },
    buttons: { attribute: false },
    entities: { attribute: false },
    hass: { attribute: false },
    disabled: { type: Boolean },
    _selected: { state: true },
    _clash: { state: true },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare entities: string[];
  declare hass?: HomeAssistant;
  declare disabled: boolean;
  declare _selected?: string;
  declare _clash?: string;

  constructor() {
    super();
    this.buttons = [];
    this.entities = [];
    this.disabled = false;
  }

  private _emit(settings: Settings): void {
    this.dispatchEvent(new CustomEvent("settings-changed", { detail: { settings }, bubbles: true, composed: true }));
  }

  private _patch(r: NotificationRule, patch: Partial<NotificationRule>): void {
    this._emit(patchRule(this.settings!, r.id, patch));
  }

  private _trigger(r: NotificationRule, patch: Partial<Condition>): void {
    this._patch(r, { trigger: { ...r.trigger, ...patch } });
  }

  private _add(): void {
    this._selected = newRuleId(this.settings!.general.notifications);
    this._emit(addRule(this.settings!));
  }

  /** Names identify rules, so a name another rule has is refused and the field shows the old one again. */
  private _rename(r: NotificationRule, id: string, input: HTMLInputElement): void {
    if (id !== r.id && ruleById(this.settings!, id)) {
      this._clash = id;
      input.value = r.id;
      return;
    }
    this._clash = undefined;
    this._selected = id;
    this._patch(r, { id });
  }

  private _buttons(r: NotificationRule) {
    const positions = [...new Set([...this.buttons, ...r.buttons])].sort((a, b) => a - b);
    return html`<div class="wide leds">
      <span>Buttons${r.buttons.length ? "" : " (none ticked: every button)"}</span>
      ${positions.map(
        (p) =>
          html`<label class="check"
            ><input
              type="checkbox"
              name="button-${p}"
              .checked=${live(r.buttons.includes(p))}
              ?disabled=${this.disabled}
              @change=${(e: Event) => this._patch(r, { buttons: withButton(r.buttons, p, checked(e)) })}
            />${p}${this.buttons.includes(p) ? "" : " (not on the device)"}</label
          >`,
      )}
    </div>`;
  }

  private _inspector(r: NotificationRule) {
    return html`<fieldset class="inspector">
      <legend>Rule ${r.id}</legend>
      <label
        >Name
        <input
          name="id"
          .value=${r.id}
          ?disabled=${this.disabled}
          @change=${(e: Event) => {
            const input = e.target as HTMLInputElement;
            this._rename(r, input.value.trim(), input);
          }}
      /></label>
      ${this._clash ? html`<p class="note clash">Another rule is already called ${this._clash}.</p>` : nothing}
      <label
        >Lights when
        <select
          name="kind"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(r, { trigger: triggerOfKind(r.trigger, str(e) as TriggerKind) })}
        >
          ${TRIGGER_KINDS.map(
            ([k, name]) => html`<option value=${k} .selected=${r.trigger.kind === k}>${name}</option>`,
          )}
        </select></label
      >
      ${conditionFields(r.trigger, this._ctx, (patch) => this._trigger(r, patch))}
      <label
        >Colour
        <input
          type="color"
          name="color"
          .value=${r.color.toLowerCase()}
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(r, { color: str(e).toUpperCase() })}
      /></label>
      ${(["front", "wall"] as const).map(
        (side) =>
          html`<label class="check"
            ><input
              type="checkbox"
              name=${side}
              .checked=${live(r.sides.includes(side))}
              ?disabled=${this.disabled}
              @change=${(e: Event) => this._patch(r, { sides: withSide(r.sides, side, checked(e)) })}
            />${side === "front" ? "Front LEDs" : "Wall LEDs"}</label
          >`,
      )}
      ${this._buttons(r)}
      <label
        >Clears
        <select
          name="clear"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(r, { clear: str(e) as NotificationRule["clear"] })}
        >
          ${CLEARING.map(([k, name]) => html`<option value=${k} .selected=${r.clear === k}>${name}</option>`)}
        </select></label
      >
      ${textField("text", "Text on the notification line", r.text, (v) => this._patch(r, { text: v }), {
        disabled: this.disabled,
      })}
      <button class="remove" ?disabled=${this.disabled} @click=${() => this._emit(removeRule(this.settings!, r.id))}>
        Remove rule
      </button>
    </fieldset>`;
  }

  private get _ctx(): EntityContext {
    return { hass: this.hass, entities: this.entities, disabled: this.disabled };
  }

  render() {
    if (!this.settings) return nothing;
    const rules = this.settings.general.notifications ?? [];
    const selected = this._selected === undefined ? undefined : ruleById(this.settings, this._selected);
    return html`
      <fieldset>
        <legend>Notification rules</legend>
        ${rules.length
          ? html`<p class="note">Highest priority first: only the first active rule lights the LEDs.</p>`
          : nothing}
        <ol class="rules">
          ${rules.map(
            (r, index) =>
              html`<li>
                <button
                  class="rule"
                  data-id=${r.id}
                  aria-pressed=${r === selected ? "true" : "false"}
                  @click=${() => {
                    this._selected = r.id;
                    this._clash = undefined;
                  }}
                >
                  ${r.id} · ${triggerSummary(r)}
                </button>
                <button
                  class="up"
                  aria-label="Move ${r.id} up"
                  ?disabled=${this.disabled || index === 0}
                  @click=${() => this._emit(moveRule(this.settings!, r.id, -1))}
                >
                  ↑
                </button>
                <button
                  class="down"
                  aria-label="Move ${r.id} down"
                  ?disabled=${this.disabled || index === rules.length - 1}
                  @click=${() => this._emit(moveRule(this.settings!, r.id, 1))}
                >
                  ↓
                </button>
              </li>`,
          )}
        </ol>
        <button class="add" ?disabled=${this.disabled} @click=${this._add}>Add a rule</button>
      </fieldset>
      ${selected ? keyed(selected.id, this._inspector(selected)) : nothing}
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
    .wide,
    .rules,
    .note {
      grid-column: 1 / -1;
    }
    .note {
      margin: 0;
    }
    .leds {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 16px;
      font-size: 14px;
    }
    .leds span {
      flex-basis: 100%;
    }
    .rules {
      display: flex;
      flex-direction: column;
      gap: 6px;
      margin: 0;
      padding-left: 20px;
    }
    .rules li > * {
      margin-right: 4px;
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
    .add {
      justify-self: start;
    }
    .remove {
      color: var(--error-color, #db4437);
      align-self: end;
    }
  `;
}

if (!customElements.get("bp-notifications-tab")) customElements.define("bp-notifications-tab", BpNotificationsTab);
