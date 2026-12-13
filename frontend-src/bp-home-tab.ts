import { LitElement, css, html, nothing } from "lit";
import { keyed } from "lit/directives/keyed.js";
import { attributeField, entityField, type EntityContext } from "./fields";
import { num, str } from "./form";
import {
  SOURCES,
  WEATHER_SHOWS,
  STARTER_LAYOUTS,
  addWidget,
  patchWidget,
  removeWidget,
  withOption,
  withSource,
  withStarter,
  type WidgetSource,
} from "./home";
import { STEP, snap, type HomeWidget } from "./home-geometry";
import type { HomeAssistant, Settings } from "./types";

const CLOCK_FORMATS = ["time", "time_12h", "date", "weekday"];
const ALIGNMENTS: [HomeWidget["align"], string][] = [
  ["left", "Left"],
  ["center", "Center"],
  ["right", "Right"],
];

const sourceName = (source: string): string => SOURCES.find(([s]) => s === source)?.[1] ?? source;

/**
 * Home widgets: a starter layout, the widget list, and an inspector for the selected widget.
 * Emits `settings-changed` with the whole new settings, and `widget-selected` with `{ id }`.
 */
export class BpHomeTab extends LitElement {
  static properties = {
    settings: { attribute: false },
    selected: { attribute: false },
    entities: { attribute: false },
    hass: { attribute: false },
    disabled: { type: Boolean },
    _starter: { state: true },
  };

  declare settings?: Settings;
  declare selected?: string;
  declare entities: string[];
  declare hass?: HomeAssistant;
  declare disabled: boolean;
  declare _starter: string;

  constructor() {
    super();
    this.entities = [];
    this.disabled = false;
    this._starter = "";
  }

  private _emit(settings: Settings): void {
    this.dispatchEvent(
      new CustomEvent("settings-changed", {
        detail: { settings },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private _select(id: string): void {
    this.dispatchEvent(
      new CustomEvent("widget-selected", {
        detail: { id },
        bubbles: true,
        composed: true,
      }),
    );
  }

  private _useStarter(): void {
    const layout = STARTER_LAYOUTS.find((l) => l.id === this._starter);
    if (!layout) return;
    this._emit(withStarter(this.settings!, layout));
    this._starter = "";
    this._select(layout.widgets[0].id);
  }

  private _add(e: Event): void {
    const select = e.target as HTMLSelectElement;
    const source = select.value as WidgetSource;
    select.value = "";
    if (!source) return;
    const { settings, id } = addWidget(this.settings!, source);
    this._emit(settings);
    this._select(id);
  }

  private _patch(w: HomeWidget, patch: Partial<HomeWidget>): void {
    this._emit(patchWidget(this.settings!, w.id, patch));
  }

  private _option(w: HomeWidget, key: string, value: unknown): void {
    this._emit(withOption(this.settings!, w.id, key, value));
  }

  /** Typed positions and widths land on the same 5 % grid as dragging; NaN stays for the backend to refuse. */
  private _snapped(name: "x" | "y" | "width" | "fontsize", value: number): number {
    if (name === "fontsize") return value;
    return name === "width" ? Math.max(STEP, snap(value)) : snap(value);
  }

  private _number(w: HomeWidget, name: "x" | "y" | "width" | "fontsize", label: string, step: number) {
    return html`<label
      >${label}
      <input
        type="number"
        name=${name}
        step=${step}
        .value=${String(w[name])}
        ?disabled=${this.disabled}
        @change=${(e: Event) => {
          const value = this._snapped(name, num(e));
          if (!Number.isNaN(value)) (e.target as HTMLInputElement).value = String(value);
          this._patch(w, { [name]: value });
        }}
    /></label>`;
  }

  private _text(w: HomeWidget, key: string, label: string, opts: { list?: string; placeholder?: string } = {}) {
    const value = w.options[key];
    return html`<label
      >${label}
      <input
        name=${key}
        list=${opts.list ?? nothing}
        placeholder=${opts.placeholder ?? nothing}
        .value=${typeof value === "string" ? value : ""}
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._option(w, key, str(e))}
    /></label>`;
  }

  private get _ctx(): EntityContext {
    return { hass: this.hass, entities: this.entities, disabled: this.disabled };
  }

  private _entity(w: HomeWidget, label: string, domains?: string[]) {
    const value = w.options.entity;
    return entityField(
      "entity",
      label,
      typeof value === "string" ? value : "",
      (v) => this._option(w, "entity", v),
      this._ctx,
      {
        domains,
      },
    );
  }

  private _attribute(w: HomeWidget) {
    const entity = typeof w.options.entity === "string" ? w.options.entity : "";
    const value = typeof w.options.attribute === "string" ? w.options.attribute : "";
    return attributeField("attribute", "Shows", entity, value, (v) => this._option(w, "attribute", v), this._ctx);
  }

  private _round(w: HomeWidget) {
    const value = w.options.round;
    return html`<label
      >Decimals
      <input
        type="number"
        name="round"
        min="0"
        placeholder="As is"
        .value=${typeof value === "number" ? String(value) : ""}
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._option(w, "round", str(e) === "" ? undefined : num(e))}
    /></label>`;
  }

  private _weatherShow(w: HomeWidget) {
    const show = w.options.show === "forecast" ? "forecast" : "condition";
    return html`<label
      >Show
      <select
        name="show"
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._option(w, "show", str(e) === "forecast" ? "forecast" : undefined)}
      >
        ${WEATHER_SHOWS.map(([v, name]) => html`<option value=${v} .selected=${show === v}>${name}</option>`)}
      </select></label
    >`;
  }

  private _template(w: HomeWidget) {
    const value = w.options.template;
    return html`<label class="wide"
      >Template
      <textarea
        name="template"
        rows="3"
        .value=${typeof value === "string" ? value : ""}
        ?disabled=${this.disabled}
        @change=${(e: Event) => this._option(w, "template", (e.target as HTMLTextAreaElement).value)}
      ></textarea>
    </label>`;
  }

  private _options(w: HomeWidget) {
    const label = this._text(w, "label", "Label");
    switch (w.source) {
      case "clock":
        return html`${this._text(w, "format", "Format", { list: "formats", placeholder: "time" })} ${label}`;
      case "entity":
        return html`${this._entity(w, "Entity")} ${this._attribute(w)} ${label} ${this._text(w, "unit", "Unit")}
        ${this._round(w)}`;
      case "weather":
        return html`${this._entity(w, "Weather entity", ["weather"])} ${this._weatherShow(w)} ${label}`;
      case "template":
        return html`${this._template(w)} ${label} ${this._text(w, "unit", "Unit")}`;
      default:
        return label;
    }
  }

  private _inspector(w: HomeWidget) {
    return html`<fieldset class="inspector">
      <legend>Widget ${w.id}</legend>
      <label
        >Shows
        <select
          name="source"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._emit(withSource(this.settings!, w.id, str(e) as WidgetSource))}
        >
          ${SOURCES.map(([s, name]) => html`<option value=${s} .selected=${w.source === s}>${name}</option>`)}
        </select></label
      >
      ${this._number(w, "x", "Left (%)", 5)} ${this._number(w, "y", "Top (%)", 5)}
      ${this._number(w, "width", "Width (%)", 5)} ${this._number(w, "fontsize", "Font size (1-10)", 1)}
      <label
        >Align
        <select
          name="align"
          ?disabled=${this.disabled}
          @change=${(e: Event) => this._patch(w, { align: str(e) as HomeWidget["align"] })}
        >
          ${ALIGNMENTS.map(([a, name]) => html`<option value=${a} .selected=${w.align === a}>${name}</option>`)}
        </select></label
      >
      ${this._options(w)}
      <button class="remove" ?disabled=${this.disabled} @click=${() => this._emit(removeWidget(this.settings!, w.id))}>
        Remove widget
      </button>
    </fieldset>`;
  }

  render() {
    const home = this.settings?.home;
    if (!home) return nothing;
    const selected = home.widgets.find((w) => w.id === this.selected);
    return html`
      <fieldset>
        <legend>Home screen</legend>
        <label
          >Starter layout
          <select name="starter" ?disabled=${this.disabled} @change=${(e: Event) => (this._starter = str(e))}>
            <option value="" .selected=${this._starter === ""}>Choose…</option>
            ${STARTER_LAYOUTS.map(
              (l) => html`<option value=${l.id} .selected=${this._starter === l.id}>${l.name}</option>`,
            )}
          </select></label
        >
        <button class="use-starter" ?disabled=${this.disabled || !this._starter} @click=${this._useStarter}>
          Replace the widgets
        </button>
        <ul class="widgets">
          ${home.widgets.map(
            (w) =>
              html`<li>
                <button
                  class="widget"
                  data-id=${w.id}
                  aria-pressed=${w.id === this.selected ? "true" : "false"}
                  @click=${() => this._select(w.id)}
                >
                  ${w.id} ·
                  ${sourceName(w.source)}${
                    typeof w.options.entity === "string" && w.options.entity ? ` · ${w.options.entity}` : ""
                  }
                </button>
              </li>`,
          )}
        </ul>
        <label
          >Add a widget
          <select name="add" ?disabled=${this.disabled} @change=${this._add}>
            <option value="">Choose…</option>
            ${SOURCES.map(([s, name]) => html`<option value=${s}>${name}</option>`)}
          </select></label
        >
      </fieldset>
      ${selected ? keyed(selected.id, this._inspector(selected)) : nothing}
      <datalist id="formats">${CLOCK_FORMATS.map((f) => html`<option value=${f}></option>`)}</datalist>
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
    label.wide,
    .widgets {
      grid-column: 1 / -1;
    }
    .widgets {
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

if (!customElements.get("bp-home-tab")) customElements.define("bp-home-tab", BpHomeTab);
