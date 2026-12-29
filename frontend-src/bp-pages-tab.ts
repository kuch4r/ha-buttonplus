import { LitElement, css, html, nothing } from "lit";
import { entityField, textField, type EntityContext } from "./fields";
import { num } from "./form";
import {
  THERMOSTAT_ROLES,
  addPage,
  assignThermostatButton,
  featurePages,
  movePage,
  newPageId,
  patchPageConfig,
  removePage,
} from "./pages";
import type { FeaturePage, HomeAssistant, PageType, Settings, ThermostatButtons } from "./types";

const csv = (items: string[]): string => items.join(", ");
const parseCsv = (value: string): string[] =>
  value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

/**
 * Page strip (Home + feature pages in order: add, remove, reorder, select) plus
 * the Thermostat and Weather configuration forms for the selected feature page.
 */
export class BpPagesTab extends LitElement {
  static properties = {
    settings: { attribute: false },
    buttons: { attribute: false },
    navigation: { attribute: false },
    entities: { attribute: false },
    hass: { attribute: false },
    selectedPage: { type: String },
    disabled: { type: Boolean },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare navigation: number[];
  declare entities: string[];
  declare hass?: HomeAssistant;
  declare selectedPage: string;
  declare disabled: boolean;

  constructor() {
    super();
    this.buttons = [];
    this.navigation = [];
    this.entities = [];
    this.selectedPage = "home";
    this.disabled = false;
  }

  protected updated(): void {
    const active = this.settings && featurePages(this.settings).find((p) => p.id === this.selectedPage);
    if (active?.type !== "thermostat") return;
    for (const [role] of THERMOSTAT_ROLES) {
      const select = this.shadowRoot?.querySelector<HTMLSelectElement>(`select[name="btn_${role}"]`);
      if (!select) continue;
      const cur = active.config.buttons[role];
      select.value = cur === null ? "" : String(cur);
    }
  }

  private _emit(settings: Settings): void {
    this.dispatchEvent(new CustomEvent("settings-changed", { detail: { settings }, bubbles: true, composed: true }));
  }

  private _select(pageId: string): void {
    this.dispatchEvent(new CustomEvent("page-selected", { detail: { pageId }, bubbles: true, composed: true }));
  }

  private _add(type: PageType): void {
    if (!this.settings) return;
    const id = newPageId(featurePages(this.settings), type);
    this._emit(addPage(this.settings, type));
    this._select(id);
  }

  private _remove(id: string): void {
    if (!this.settings) return;
    this._emit(removePage(this.settings, id));
    if (this.selectedPage === id) this._select("home");
  }

  private _move(id: string, delta: -1 | 1): void {
    if (!this.settings) return;
    this._emit(movePage(this.settings, id, delta));
  }

  private _thermostatForm(page: Extract<FeaturePage, { type: "thermostat" }>, ctx: EntityContext) {
    const cfg = page.config;
    const assignable = this.buttons.filter((b) => !this.navigation.includes(b));
    const patch = (p: Partial<typeof cfg>) => this._emit(patchPageConfig(this.settings!, page.id, p));
    const assign = (role: keyof ThermostatButtons, value: string) =>
      this._emit(assignThermostatButton(this.settings!, page.id, role, value === "" ? null : Number(value)));

    return html`
      <div class="form">
        <h3>Thermostat (${page.id})</h3>
        ${entityField("entity", "Climate entity", cfg.entity, (entity) => patch({ entity }), ctx, {
          domains: ["climate"],
          placeholder: "climate.room",
        })}
        <label
          >Temperature step
          <input
            type="number"
            name="step"
            min="0.1"
            max="10"
            step="0.1"
            .value=${String(cfg.step)}
            ?disabled=${this.disabled}
            @change=${(e: Event) => {
              const v = num(e);
              if (v !== undefined && v > 0 && v <= 10) patch({ step: v });
            }}
          />
        </label>
        ${textField(
          "window_sensors",
          "Window sensors (comma-separated)",
          csv(cfg.window_sensors),
          (v) => patch({ window_sensors: parseCsv(v) }),
          { placeholder: "binary_sensor.window", disabled: this.disabled },
        )}
        ${textField(
          "vacation_presets",
          "Vacation presets (comma-separated)",
          csv(cfg.vacation_presets),
          (v) => patch({ vacation_presets: parseCsv(v) }),
          { placeholder: "away", disabled: this.disabled },
        )}
        ${entityField("pm25_entity", "PM2.5 sensor (optional)", cfg.pm25_entity, (pm25_entity) => patch({ pm25_entity }), ctx, {
          domains: ["sensor"],
        })}
        ${entityField("co2_entity", "CO2 sensor (optional)", cfg.co2_entity, (co2_entity) => patch({ co2_entity }), ctx, {
          domains: ["sensor"],
        })}
        <div class="roles">
          <h4>Buttons</h4>
          ${THERMOSTAT_ROLES.map(([role, label]) => {
            const cur = cfg.buttons[role];
            const conflict = cur !== null && !assignable.includes(cur);
            return html`
              <label
                >${label}
                <select
                  name=${`btn_${role}`}
                  ?disabled=${this.disabled}
                  @change=${(e: Event) => assign(role, (e.target as HTMLSelectElement).value)}
                >
                  <option value="" ?selected=${cur === null}>None</option>
                  ${conflict
                    ? html`<option value=${String(cur)} ?selected=${true}>
                        Button ${cur} (reserved for navigation)
                      </option>`
                    : nothing}
                  ${assignable.map(
                    (b) => html`<option value=${String(b)} ?selected=${cur === b}>Button ${b}</option>`,
                  )}
                </select>
              </label>
            `;
          })}
        </div>
      </div>
    `;
  }

  private _weatherForm(page: Extract<FeaturePage, { type: "weather" }>, ctx: EntityContext) {
    const cfg = page.config;
    const patch = (p: Partial<typeof cfg>) => this._emit(patchPageConfig(this.settings!, page.id, p));
    return html`
      <div class="form">
        <h3>Weather (${page.id})</h3>
        ${entityField("entity", "Weather entity", cfg.entity, (entity) => patch({ entity }), ctx, {
          domains: ["weather"],
          placeholder: "weather.home",
        })}
        ${entityField(
          "temperature_entity",
          "Outdoor temperature sensor (optional)",
          cfg.temperature_entity,
          (temperature_entity) => patch({ temperature_entity }),
          ctx,
          { domains: ["sensor"], deviceClasses: ["temperature"] },
        )}
        <label
          >Rain threshold (%)
          <input
            type="number"
            name="rain_threshold"
            min="0"
            max="100"
            step="5"
            .value=${String(cfg.rain_threshold)}
            ?disabled=${this.disabled}
            @change=${(e: Event) => {
              const v = num(e);
              if (v !== undefined && v >= 0 && v <= 100) patch({ rain_threshold: Math.round(v) });
            }}
          />
        </label>
      </div>
    `;
  }

  render() {
    if (!this.settings) return nothing;
    const pages = featurePages(this.settings);
    const active = pages.find((p) => p.id === this.selectedPage);
    const ctx: EntityContext = { hass: this.hass, entities: this.entities, disabled: this.disabled };

    return html`
      <fieldset>
        <legend>Pages</legend>
        <div class="strip">
          <button
            type="button"
            class="tab ${this.selectedPage === "home" ? "active" : ""}"
            @click=${() => this._select("home")}
          >
            1. Home
          </button>
          ${pages.map(
            (page, i) => html`
              <span class="page-chip">
                <button
                  type="button"
                  class="tab ${this.selectedPage === page.id ? "active" : ""}"
                  @click=${() => this._select(page.id)}
                >
                  ${i + 2}. ${page.id}
                </button>
                <button
                  type="button"
                  class="mini"
                  aria-label=${`Move ${page.id} left`}
                  ?disabled=${this.disabled || i === 0}
                  @click=${() => this._move(page.id, -1)}
                >
                  ‹
                </button>
                <button
                  type="button"
                  class="mini"
                  aria-label=${`Move ${page.id} right`}
                  ?disabled=${this.disabled || i === pages.length - 1}
                  @click=${() => this._move(page.id, 1)}
                >
                  ›
                </button>
                <button
                  type="button"
                  class="mini remove"
                  aria-label=${`Remove ${page.id}`}
                  ?disabled=${this.disabled}
                  @click=${() => this._remove(page.id)}
                >
                  ×
                </button>
              </span>
            `,
          )}
          <button type="button" class="add" ?disabled=${this.disabled} @click=${() => this._add("thermostat")}>
            + Thermostat
          </button>
          <button type="button" class="add" ?disabled=${this.disabled} @click=${() => this._add("weather")}>
            + Weather
          </button>
        </div>
        ${active?.type === "thermostat" ? this._thermostatForm(active, ctx) : nothing}
        ${active?.type === "weather" ? this._weatherForm(active, ctx) : nothing}
      </fieldset>
    `;
  }

  static styles = css`
    fieldset {
      border: 1px solid var(--divider-color, #ddd);
      border-radius: 6px;
      padding: 12px;
      margin: 0 0 12px;
    }
    .strip {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
      margin-bottom: 10px;
    }
    .page-chip {
      display: inline-flex;
      align-items: center;
      gap: 2px;
    }
    button {
      font: inherit;
      padding: 4px 10px;
      border-radius: 4px;
      border: 1px solid var(--divider-color, #ccc);
      background: var(--card-background-color, #fff);
      cursor: pointer;
    }
    button.active {
      background: var(--primary-color, #03a9f4);
      color: var(--text-primary-color, #fff);
      border-color: transparent;
    }
    button.mini {
      padding: 4px 6px;
    }
    button:disabled {
      opacity: 0.45;
      cursor: default;
    }
    .form {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    label {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .roles {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
      gap: 8px;
    }
    h3,
    h4 {
      margin: 6px 0 2px;
      grid-column: 1 / -1;
    }
  `;
}

if (!customElements.get("bp-pages-tab")) customElements.define("bp-pages-tab", BpPagesTab);
