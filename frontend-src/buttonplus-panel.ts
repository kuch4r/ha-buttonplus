import { LitElement, css, html } from "lit";
import { keyed } from "lit/directives/keyed.js";
import "./bp-device-editor";
import { errorMessage, listDevices } from "./api";
import { loadEntityPicker } from "./ha-elements";
import type { Device, HomeAssistant } from "./types";

export class ButtonPlusPanel extends LitElement {
  static properties = {
    hass: { attribute: false },
    narrow: { type: Boolean },
    _devices: { state: true },
    _error: { state: true },
    _selected: { state: true },
  };

  declare hass: HomeAssistant;
  declare narrow: boolean;
  declare _devices?: Device[];
  declare _error?: string;
  declare _selected?: string;
  private _requested = false;

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this._requested = false;
  }

  protected updated(): void {
    if (this.hass && !this._requested) {
      this._requested = true;
      this._load();
    }
  }

  private async _load(): Promise<void> {
    try {
      const [devices] = await Promise.all([listDevices(this.hass), loadEntityPicker()]);
      this._devices = devices;
      if (this._devices.length) this._selected = this._devices[0].entry_id;
    } catch (err) {
      this._error = errorMessage(err);
    }
  }

  render() {
    return html`
      <header>
        <ha-menu-button .hass=${this.hass} .narrow=${this.narrow}></ha-menu-button>
        <span>Button+</span>
      </header>
      <main>
        ${this._error
          ? html`<p class="error">${this._error}</p>`
          : this._devices === undefined
            ? html`<p>Loading…</p>`
            : this._devices.length === 0
              ? html`<p>No Button+ devices are set up.</p>`
              : html`<ul>
                  ${this._devices.map(
                    (d) => html`<li>
                      <button
                        class=${d.entry_id === this._selected ? "selected" : ""}
                        aria-pressed=${d.entry_id === this._selected ? "true" : "false"}
                        @click=${() => (this._selected = d.entry_id)}
                      >
                      <strong>${d.title}</strong>
                      <span>${d.host}</span>
                      <span>${d.firmware ?? "firmware unknown"}</span>
                      <span class=${d.online ? "online" : "offline"}>${d.online ? "online" : "offline"}</span>
                      </button>
                    </li>`,
                  )}
                </ul>
                ${this._selected
                  ? keyed(
                      this._selected,
                      html`<bp-device-editor .hass=${this.hass} .entryId=${this._selected}></bp-device-editor>`,
                    )
                  : ""}`}
      </main>
    `;
  }

  static styles = css`
    :host {
      display: block;
      color: var(--primary-text-color);
      background: var(--primary-background-color);
      min-height: 100vh;
    }
    header {
      display: flex;
      align-items: center;
      gap: 8px;
      height: 56px;
      font-size: 20px;
      padding: 0 16px;
      background: var(--app-header-background-color, var(--primary-color));
      color: var(--app-header-text-color, white);
    }
    main {
      padding: 16px;
    }
    ul {
      padding: 0;
      list-style: none;
    }
    li button {
      display: flex;
      gap: 16px;
      width: 100%;
      padding: 8px;
      border: none;
      border-radius: 4px;
      background: none;
      color: inherit;
      font: inherit;
      text-align: left;
      cursor: pointer;
    }
    li button.selected {
      background: var(--secondary-background-color);
    }
    .online {
      color: var(--success-color);
    }
    .offline,
    .error {
      color: var(--error-color);
    }
  `;
}

if (!customElements.get("buttonplus-panel")) customElements.define("buttonplus-panel", ButtonPlusPanel);
