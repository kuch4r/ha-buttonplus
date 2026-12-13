import { LitElement, css, html } from "lit";
import { entityField } from "./fields";
import { num, str } from "./form";
import { navigationWith, withBrightness, withGeneral } from "./general";
import type { Brightness, BrightnessMode, HomeAssistant, Navigation, Settings } from "./types";

const MODES: [BrightnessMode, string][] = [
  ["lux", "Light sensor"],
  ["sun", "Sun elevation"],
  ["time", "Fixed times"],
];

/** General settings form. Emits `settings-changed` with the whole new settings object. */
export class BpGeneralTab extends LitElement {
  static properties = {
    settings: { attribute: false },
    buttons: { attribute: false },
    entities: { attribute: false },
    hass: { attribute: false },
    disabled: { type: Boolean },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare entities: string[];
  declare hass?: HomeAssistant;
  declare disabled: boolean;

  constructor() {
    super();
    this.buttons = [];
    this.entities = [];
    this.disabled = false;
  }

  private _emit(settings: Settings): void {
    this.dispatchEvent(new CustomEvent("settings-changed", { detail: { settings }, bubbles: true, composed: true }));
  }

  private _brightness(patch: Partial<Brightness>): void {
    this._emit(withBrightness(this.settings!, patch));
  }

  private _nav(side: keyof Navigation, e: Event): void {
    const value = str(e);
    const nav = navigationWith(
      this.settings!.general.navigation,
      side,
      value === "" ? null : Number(value),
      this.buttons,
    );
    this._emit(withGeneral(this.settings!, { navigation: nav }));
  }

  private _navSelect(side: keyof Navigation, label: string) {
    const current = this.settings!.general.navigation[side];
    return html`<label
      >${label}
      <select name="nav-${side}" ?disabled=${this.disabled} @change=${(e: Event) => this._nav(side, e)}>
        <option value="" .selected=${current === null}>Beside the screen</option>
        ${this.buttons.map((p) => html`<option value=${p} .selected=${current === p}>Button ${p}</option>`)}
      </select></label
    >`;
  }

  private _number(name: keyof Brightness, label: string, step = 1) {
    const b = this.settings!.general.brightness;
    return html`<label
      >${label}
      <input
        type="number"
        name=${name}
        step=${step}
        .value=${String(b[name])}
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._brightness({ [name]: num(e) })}
    /></label>`;
  }

  private _time(name: "day_start" | "night_start", label: string) {
    return html`<label
      >${label}
      <input
        type="time"
        name=${name}
        .value=${this.settings!.general.brightness[name]}
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._brightness({ [name]: str(e) })}
    /></label>`;
  }

  private _modeFields(b: Brightness) {
    switch (b.mode) {
      case "lux":
        return html`${entityField(
          "sensor",
          "Illuminance sensor",
          b.sensor ?? "",
          (v) => this._brightness({ sensor: v || null }),
          { hass: this.hass, entities: this.entities, disabled: this.disabled },
          { domains: ["sensor"], deviceClasses: ["illuminance"], placeholder: "The device's own sensor" },
        )}
        ${this._number("dark_lux", "Dark at (lx)", 0.1)} ${this._number("bright_lux", "Bright at (lx)", 0.1)}`;
      case "sun":
        return html`${this._number("low_elevation", "Darkest below (°)", 0.1)}
        ${this._number("high_elevation", "Brightest above (°)", 0.1)}`;
      case "time":
        return html``;
    }
  }

  render() {
    if (!this.settings) return html``;
    const g = this.settings.general;
    const b = g.brightness;
    return html`
      <fieldset>
        <legend>Navigation</legend>
        ${this._navSelect("previous", "Previous page")} ${this._navSelect("next", "Next page")}
        <label
          >Back to Home after (s, 0 = never)
          <input
            type="number"
            name="inactivity_timeout"
            min="0"
            max="3600"
            .value=${String(g.inactivity_timeout)}
            ?disabled=${this.disabled}
            @change=${(e: Event) => this._emit(withGeneral(this.settings!, { inactivity_timeout: num(e) }))}
        /></label>
      </fieldset>
      <fieldset>
        <legend>Brightness</legend>
        <label
          >Follows
          <select
            name="mode"
            ?disabled=${this.disabled}
            @change=${(e: Event) => this._brightness({ mode: str(e) as BrightnessMode })}
          >
            ${MODES.map(([mode, label]) => html`<option value=${mode} .selected=${b.mode === mode}>${label}</option>`)}
          </select></label
        >
        ${this._number("minimum", "Minimum (%)")} ${this._number("maximum", "Maximum (%)")} ${this._modeFields(b)}
        ${
          b.mode === "time" || b.night_off
            ? html`${this._time("day_start", "Day starts")} ${this._time("night_start", "Night starts")}`
            : ""
        }
        ${this._number("hysteresis", "Ignore changes below (points)")}
        <label class="check"
          ><input
            type="checkbox"
            name="night_off"
            .checked=${b.night_off}
            ?disabled=${this.disabled}
            @change=${(e: Event) => this._brightness({ night_off: (e.target as HTMLInputElement).checked })}
          />
          Screen off at night (a press wakes it)</label
        >
      </fieldset>
    `;
  }

  static styles = css`
    fieldset {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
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
      grid-column: 1 / -1;
    }
    input,
    select {
      font: inherit;
      padding: 6px;
      color: var(--primary-text-color);
      background: var(--card-background-color, transparent);
      border: 1px solid var(--divider-color, #ccc);
      border-radius: 4px;
    }
  `;
}

if (!customElements.get("bp-general-tab")) customElements.define("bp-general-tab", BpGeneralTab);
