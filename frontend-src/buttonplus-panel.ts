import { LitElement, css, html } from "lit";
import { errorMessage, listDevices } from "./api";
import type { Device, HomeAssistant } from "./types";

export class ButtonPlusPanel extends LitElement {
  static properties = {
    hass: { attribute: false },
    narrow: { type: Boolean },
    _devices: { state: true },
    _error: { state: true },
  };

  declare hass: HomeAssistant;
  declare narrow: boolean;
  declare _devices?: Device[];
  declare _error?: string;
  private _requested = false;

  protected updated(): void {
    if (this.hass && !this._requested) {
      this._requested = true;
      this._load();
    }
  }

  private async _load(): Promise<void> {
    try {
      this._devices = await listDevices(this.hass);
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
                      <strong>${d.title}</strong>
                      <span>${d.host}</span>
                      <span>${d.firmware ?? "firmware unknown"}</span>
                      <span class=${d.online ? "online" : "offline"}>${d.online ? "online" : "offline"}</span>
                    </li>`,
                  )}
                </ul>`}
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
    li {
      display: flex;
      gap: 16px;
      padding: 8px 0;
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
