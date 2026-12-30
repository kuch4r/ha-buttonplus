import { LitElement, css, html, nothing } from "lit";
import { entityField, textField, type EntityContext } from "./fields";
import { num } from "./form";
import {
  LIGHT_BUTTON_KINDS,
  THERMOSTAT_ROLES,
  addPage,
  assignThermostatButton,
  defaultLightButton,
  featurePages,
  movePage,
  newPageId,
  patchPageConfig,
  removeLightButton,
  removePage,
  setLightButton,
} from "./pages";
import type {
  FeaturePage,
  HomeAssistant,
  LightButtonKind,
  PageType,
  Settings,
  ThermostatButtons,
} from "./types";

const csv = (items: string[]): string => items.join(", ");
const parseCsv = (value: string): string[] =>
  value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
const parseUniqueCsv = (value: string): string[] => Array.from(new Set(parseCsv(value)));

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
    selectedButton: { attribute: false },
    disabled: { type: Boolean },
  };

  declare settings?: Settings;
  declare buttons: number[];
  declare navigation: number[];
  declare entities: string[];
  declare hass?: HomeAssistant;
  declare selectedPage: string;
  declare selectedButton: number | null;
  declare disabled: boolean;

  constructor() {
    super();
    this.buttons = [];
    this.navigation = [];
    this.entities = [];
    this.selectedPage = "home";
    this.selectedButton = null;
    this.disabled = false;
  }

  protected updated(): void {
    const active = this.settings && featurePages(this.settings).find((p) => p.id === this.selectedPage);
    if (active?.type === "thermostat") {
      for (const [role] of THERMOSTAT_ROLES) {
        const select = this.shadowRoot?.querySelector<HTMLSelectElement>(`select[name="btn_${role}"]`);
        if (!select) continue;
        const cur = active.config.buttons[role];
        select.value = cur === null ? "" : String(cur);
      }
    } else if (active?.type === "lights") {
      const byPos = new Map(active.config.buttons.map((b) => [b.button, b]));
      const positions = new Set([...this.buttons, ...active.config.buttons.map((b) => b.button)]);
      for (const pos of positions) {
        const select = this.shadowRoot?.querySelector<HTMLSelectElement>(`select[name="light_kind_${pos}"]`);
        if (!select) continue;
        select.value = byPos.get(pos)?.kind ?? "";
      }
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

  private _lightsForm(page: Extract<FeaturePage, { type: "lights" }>, ctx: EntityContext) {
    const cfg = page.config;
    const assignable = this.buttons.filter((b) => !this.navigation.includes(b));
    const byPos = new Map(cfg.buttons.map((b) => [b.button, b]));
    const positions = Array.from(new Set([...assignable, ...cfg.buttons.map((b) => b.button)])).sort((a, b) => a - b);
    const patch = (p: Partial<typeof cfg>) => this._emit(patchPageConfig(this.settings!, page.id, p));

    return html`
      <div class="form">
        <h3>Lights (${page.id})</h3>
        ${entityField("dim_entity", "Dim target light (optional)", cfg.dim_entity, (dim_entity) => patch({ dim_entity }), ctx, {
          domains: ["light"],
          placeholder: "light.living_room",
        })}
        <label
          >Dim step (%)
          <input
            type="number"
            name="dim_step"
            min="1"
            max="50"
            step="1"
            .value=${String(cfg.dim_step)}
            ?disabled=${this.disabled}
            @change=${(e: Event) => {
              const input = e.target as HTMLInputElement;
              const v = num(e);
              if (v !== undefined && v >= 1 && v <= 50) {
                const rounded = Math.round(v);
                input.value = String(rounded);
                patch({ dim_step: rounded });
              } else {
                input.value = String(cfg.dim_step);
              }
            }}
          />
        </label>
        <div class="light-buttons">
          <h4>Buttons (click a button in the preview to highlight it)</h4>
          ${positions.map((pos) => {
            const btn = byPos.get(pos);
            const conflict = this.navigation.includes(pos);
            return html`
              <div
                class="light-btn ${this.selectedButton === pos ? "selected" : ""}"
                data-button=${String(pos)}
                @click=${() =>
                  this.dispatchEvent(
                    new CustomEvent("button-selected", {
                      detail: { position: pos },
                      bubbles: true,
                      composed: true,
                    }),
                  )}
              >
                <label
                  >Button ${pos}${conflict ? " (reserved for navigation)" : ""}
                  <select
                    name=${`light_kind_${pos}`}
                    ?disabled=${this.disabled}
                    @change=${(e: Event) => {
                      const val = (e.target as HTMLSelectElement).value;
                      if (val === "") {
                        this._emit(removeLightButton(this.settings!, page.id, pos));
                      } else {
                        const kind = val as LightButtonKind;
                        const base = btn ? { ...btn, kind } : defaultLightButton(pos, kind);
                        const next = {
                          ...base,
                          entity: kind === "light" ? base.entity : "",
                          scenes: kind === "scenes" ? base.scenes : [],
                        };
                        this._emit(setLightButton(this.settings!, page.id, next));
                      }
                    }}
                  >
                    <option value="" ?selected=${!btn}>None</option>
                    ${LIGHT_BUTTON_KINDS.map(
                      ([k, label]) => html`<option value=${k} ?selected=${btn?.kind === k}>${label}</option>`,
                    )}
                  </select>
                </label>
                ${btn?.kind === "light"
                  ? entityField(
                      `light_entity_${pos}`,
                      "Light entity",
                      btn.entity,
                      (entity) => this._emit(setLightButton(this.settings!, page.id, { ...btn, entity })),
                      ctx,
                      { domains: ["light"], placeholder: "light.kitchen" },
                    )
                  : nothing}
                ${btn?.kind === "scenes"
                  ? textField(
                      `light_scenes_${pos}`,
                      "Scenes (comma-separated, cycles in order)",
                      csv(btn.scenes),
                      (v) =>
                        this._emit(setLightButton(this.settings!, page.id, { ...btn, scenes: parseUniqueCsv(v) })),
                      { placeholder: "scene.relax, scene.bright", disabled: this.disabled },
                    )
                  : nothing}
                ${btn
                  ? html`
                      ${textField(
                        `light_label_${pos}`,
                        "Label (optional)",
                        btn.label,
                        (label) => this._emit(setLightButton(this.settings!, page.id, { ...btn, label })),
                        { disabled: this.disabled },
                      )}
                      ${btn.kind === "light" || btn.kind === "scenes"
                        ? html`
                            <label
                              >LED color
                              <input
                                type="color"
                                name=${`light_color_${pos}`}
                                .value=${btn.color}
                                ?disabled=${this.disabled}
                                @change=${(e: Event) =>
                                  this._emit(
                                    setLightButton(this.settings!, page.id, {
                                      ...btn,
                                      color: (e.target as HTMLInputElement).value.toUpperCase(),
                                    }),
                                  )}
                              />
                            </label>
                          `
                        : nothing}
                    `
                  : nothing}
              </div>
            `;
          })}
        </div>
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
          <button type="button" class="add" ?disabled=${this.disabled} @click=${() => this._add("lights")}>
            + Lights
          </button>
        </div>
        ${active?.type === "thermostat" ? this._thermostatForm(active, ctx) : nothing}
        ${active?.type === "weather" ? this._weatherForm(active, ctx) : nothing}
        ${active?.type === "lights" ? this._lightsForm(active, ctx) : nothing}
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
    .light-buttons {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .light-btn {
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding: 8px;
      border: 1px solid var(--divider-color, #e0e0e0);
      border-radius: 4px;
    }
    .light-btn.selected {
      border-color: var(--primary-color, #03a9f4);
      box-shadow: 0 0 0 1px var(--primary-color, #03a9f4);
    }
    h3,
    h4 {
      margin: 6px 0 2px;
      grid-column: 1 / -1;
    }
  `;
}

if (!customElements.get("bp-pages-tab")) customElements.define("bp-pages-tab", BpPagesTab);
