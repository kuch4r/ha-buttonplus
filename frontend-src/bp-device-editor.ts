import { LitElement, css, html, nothing } from "lit";
import "./bp-device-preview";
import type { WidgetGeometry } from "./bp-device-preview";
import "./bp-buttons-tab";
import "./bp-general-tab";
import "./bp-home-tab";
import "./bp-notifications-tab";
import "./bp-pages-tab";
import { previewPageNumber } from "./pages";
import {
  applySettings,
  errorCode,
  errorMessage,
  getSettings,
  getStatus,
  savedRevision,
  subscribePreview,
  validateSettings,
} from "./api";
import { buttonPositions, problemText, statusSummary } from "./general";
import { withDraftGeometry } from "./home-geometry";
import { navPositions } from "./indicators";
import type { DeviceStatus, HomeAssistant, PageModel, Problem, Settings } from "./types";

/** One device: status banner, General settings with Apply, and the live preview. */
export class BpDeviceEditor extends LitElement {
  static properties = {
    hass: { attribute: false },
    entryId: { attribute: false },
    _settings: { state: true },
    _status: { state: true },
    _model: { state: true },
    _problems: { state: true },
    _invalid: { state: true },
    _error: { state: true },
    _stale: { state: true },
    _dirty: { state: true },
    _applying: { state: true },
    _selected: { state: true },
    _button: { state: true },
    _page: { state: true },
  };

  declare hass: HomeAssistant;
  declare entryId: string;
  declare _settings?: Settings;
  declare _status?: DeviceStatus;
  declare _model?: PageModel;
  declare _problems: Problem[];
  declare _invalid?: string;
  declare _error?: string;
  declare _stale: boolean;
  declare _dirty: boolean;
  declare _applying: boolean;
  declare _selected?: string;
  declare _button?: number;
  declare _page: string;
  private _revision = 0;
  private _validation = 0;
  private _unsubscribe?: Promise<() => void>;

  constructor() {
    super();
    this._problems = [];
    this._stale = false;
    this._dirty = false;
    this._applying = false;
    this._page = "home";
  }

  protected firstUpdated(): void {
    this._unsubscribe = subscribePreview(this.hass, this.entryId, (model) => (this._model = model));
    this._unsubscribe.catch((err) => (this._error = errorMessage(err)));
    this._load();
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this._unsubscribe?.then((unsub) => unsub()).catch(() => undefined);
    this._unsubscribe = undefined;
  }

  private async _load(): Promise<void> {
    try {
      const [{ settings, revision }, status] = await Promise.all([
        getSettings(this.hass, this.entryId),
        getStatus(this.hass, this.entryId),
      ]);
      this._settings = settings;
      this._revision = revision;
      this._status = status;
      this._problems = status.problems;
      this._invalid = this._error = undefined;
      this._stale = this._dirty = false;
    } catch (err) {
      this._error = errorMessage(err);
    }
  }

  private async _refreshStatus(): Promise<void> {
    try {
      this._status = await getStatus(this.hass, this.entryId);
    } catch (err) {
      this._error = errorMessage(err);
    }
  }

  private _changed(e: CustomEvent<{ settings: Settings }>): Promise<void> {
    return this._update(e.detail.settings);
  }

  /** A widget dragged or resized in the preview: the draft takes its snapped geometry. */
  private _widgetChanged(e: CustomEvent<WidgetGeometry>): Promise<void> | undefined {
    const settings = this._settings;
    if (!settings?.home) return undefined;
    const { id, x, y, width } = e.detail;
    const widgets = settings.home.widgets.map((w) => (w.id === id ? { ...w, x, y, width } : w));
    return this._update({ ...settings, home: { ...settings.home, widgets } });
  }

  private _select(e: CustomEvent<{ id: string }>): void {
    this._selected = e.detail.id;
  }

  private _selectButton(e: CustomEvent<{ position: number }>): void {
    this._button = e.detail.position;
  }

  private _selectPage(e: CustomEvent<{ pageId: string }>): void {
    this._page = e.detail.pageId;
  }

  private async _update(settings: Settings): Promise<void> {
    this._settings = settings;
    this._dirty = true;
    this._error = undefined;
    const check = ++this._validation;
    try {
      const { problems } = await validateSettings(this.hass, this.entryId, settings);
      if (check !== this._validation) return;
      this._problems = problems;
      this._invalid = undefined;
    } catch (err) {
      if (check !== this._validation) return;
      this._problems = [];
      this._invalid = errorMessage(err);
    }
  }

  private async _apply(): Promise<void> {
    if (!this._settings) return;
    this._applying = true;
    this._error = undefined;
    try {
      const { revision } = await applySettings(this.hass, this.entryId, this._settings, this._revision);
      this._revision = revision;
      this._dirty = false;
    } catch (err) {
      this._stale = errorCode(err) === "stale_revision";
      this._error = errorMessage(err);
      const saved = savedRevision(err);
      if (saved !== undefined) {
        this._revision = saved;
        this._dirty = false;
      }
    } finally {
      this._applying = false;
    }
    await this._refreshStatus();
  }

  /** The preview shows the saved settings; with unsaved edits, Home widgets are placed where the draft has them. */
  private _previewModel(): PageModel | undefined {
    const widgets = this._dirty ? this._settings?.home?.widgets : undefined;
    return this._model && widgets ? withDraftGeometry(this._model, widgets) : this._model;
  }

  private _banner() {
    const summary = this._status ? statusSummary(this._status) : undefined;
    return html`
      ${summary ? html`<div class="banner ${summary.level}" role="status">${summary.text}</div>` : nothing}
      ${this._error
        ? html`<div class="banner error" role="alert">
            ${this._error}
            ${this._stale ? html`<button class="reload" @click=${this._load}>Reload</button>` : nothing}
          </div>`
        : nothing}
      ${this._invalid ? html`<div class="banner error invalid">${this._invalid}</div>` : nothing}
      ${this._status?.warnings?.length
        ? html`<ul class="warnings">
            ${this._status.warnings.map((p) => html`<li>${problemText(p)}</li>`)}
          </ul>`
        : nothing}
      ${this._problems.length
        ? html`<ul class="problems">
            ${this._problems.map((p) => html`<li>${problemText(p)}</li>`)}
          </ul>`
        : nothing}
    `;
  }

  render() {
    const blocked = this._applying || !!this._invalid || this._problems.length > 0;
    const connectors = this._model?.connectors ?? [];
    const entities = Object.keys(this.hass.states ?? {});
    return html`
      ${this._banner()}
      <div class="layout">
        <section>
          <bp-general-tab
            .settings=${this._settings}
            .buttons=${buttonPositions(connectors)}
            .entities=${entities}
            .hass=${this.hass}
            ?disabled=${this._applying}
            @settings-changed=${this._changed}
          ></bp-general-tab>
          <bp-notifications-tab
            .settings=${this._settings}
            .buttons=${buttonPositions(connectors)}
            .entities=${entities}
            .hass=${this.hass}
            ?disabled=${this._applying}
            @settings-changed=${this._changed}
          ></bp-notifications-tab>
          <bp-pages-tab
            .settings=${this._settings}
            .buttons=${buttonPositions(connectors)}
            .navigation=${this._settings ? navPositions(connectors, this._settings.general.navigation) : []}
            .entities=${entities}
            .hass=${this.hass}
            .selectedPage=${this._page}
            .selectedButton=${this._button}
            ?disabled=${this._applying}
            @settings-changed=${this._changed}
            @page-selected=${this._selectPage}
            @button-selected=${this._selectButton}
          ></bp-pages-tab>
          ${this._settings?.home && this._page === "home"
            ? html`<bp-home-tab
                .settings=${this._settings}
                .selected=${this._selected}
                .entities=${entities}
                .hass=${this.hass}
                ?disabled=${this._applying}
                @settings-changed=${this._changed}
                @widget-selected=${this._select}
              ></bp-home-tab>`
            : nothing}
          ${this._settings?.home && this._page === "home"
            ? html`<bp-buttons-tab
                .settings=${this._settings}
                .buttons=${buttonPositions(connectors)}
                .navigation=${navPositions(connectors, this._settings.general.navigation)}
                .selected=${this._button}
                .entities=${entities}
                .hass=${this.hass}
                ?disabled=${this._applying}
                @settings-changed=${this._changed}
                @button-selected=${this._selectButton}
              ></bp-buttons-tab>`
            : nothing}
          <button class="apply" ?disabled=${!this._settings || blocked} @click=${this._apply}>
            ${this._applying ? "Applying…" : this._dirty ? "Apply" : "Apply again"}
          </button>
        </section>
        <bp-device-preview
          .model=${this._previewModel()}
          .page=${previewPageNumber(this._model, this._page, this._settings)}
          ?editable=${((this._page === "home" && !!this._settings?.home) ||
            this._settings?.pages?.some((p) => p.id === this._page && p.type === "lights")) &&
          !this._applying}
          .selected=${this._selected}
          .selectedButton=${this._button}
          @widget-changed=${this._widgetChanged}
          @widget-selected=${this._select}
          @button-selected=${this._selectButton}
        ></bp-device-preview>
      </div>
    `;
  }

  static styles = css`
    .banner {
      padding: 8px 12px;
      border-radius: 4px;
      margin-bottom: 8px;
      color: var(--text-primary-color, #fff);
    }
    .banner.ok {
      background: var(--success-color, #43a047);
    }
    .banner.warning {
      background: var(--warning-color, #ffa600);
    }
    .banner.error {
      background: var(--error-color, #db4437);
    }
    .problems {
      color: var(--error-color, #db4437);
    }
    .warnings {
      color: var(--warning-color, #ffa600);
    }
    .layout {
      display: flex;
      flex-wrap: wrap;
      gap: 24px;
      align-items: flex-start;
    }
    section {
      flex: 1 1 400px;
    }
    button {
      font: inherit;
      padding: 8px 16px;
      border: none;
      border-radius: 4px;
      background: var(--primary-color, #03a9f4);
      color: var(--text-primary-color, #fff);
      cursor: pointer;
    }
    button:disabled {
      opacity: 0.5;
      cursor: default;
    }
    .reload {
      margin-left: 8px;
      background: rgba(0, 0, 0, 0.2);
    }
  `;
}

if (!customElements.get("bp-device-editor")) customElements.define("bp-device-editor", BpDeviceEditor);
