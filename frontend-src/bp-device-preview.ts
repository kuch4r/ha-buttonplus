import { LitElement, css, html, nothing } from "lit";
import { styleMap } from "lit/directives/style-map.js";
import { itemStyle, itemText, itemsOn, rows, svgSrc, type Row } from "./preview-geometry";
import type { PageModel, PreviewButton } from "./types";

const OFF = "#000000";

/** Front LED as a coloured edge, wall LED as a glow; dark LEDs draw nothing. */
export function ledStyle(button: PreviewButton | undefined): Record<string, string> {
  const front = button?.leds?.front;
  const wall = button?.leds?.wall;
  return {
    ...(front && front !== OFF ? { "border-bottom": `4px solid ${front}` } : {}),
    ...(wall && wall !== OFF ? { "box-shadow": `0 0 10px 2px ${wall}` } : {}),
  };
}

/** Draws the device as the page model describes it: modules top to bottom, screen items, button faces. */
export class BpDevicePreview extends LitElement {
  static properties = {
    model: { attribute: false },
    page: { type: Number },
  };

  declare model?: PageModel;
  declare page: number;

  constructor() {
    super();
    this.page = 1;
  }

  private _button(button: PreviewButton | undefined, side: "left" | "right") {
    const leds = ledStyle(button);
    return html`<div class="button ${side}" data-buttonid=${button?.buttonid ?? nothing} style=${styleMap(leds)}>
      ${button?.toplabel ? html`<span class="toplabel">${button.toplabel}</span>` : nothing}
      ${button?.svg ? html`<img alt="" src=${svgSrc(button.svg)} />` : nothing}
      ${button?.label ? html`<span class="label">${button.label}</span>` : nothing}
    </div>`;
  }

  private _row(row: Row, model: PageModel) {
    if (row.module === "none") return nothing;
    const middle =
      row.module === "display"
        ? html`<div class="screen">
            ${itemsOn(model, this.page).map(
              (item) =>
                html`<div class="item" data-itemid=${item.displayitemid} style=${styleMap(itemStyle(item))}>
                  ${itemText(item)}
                </div>`,
            )}
          </div>`
        : row.module === "unknown"
          ? html`<div class="unknown">Unknown module</div>`
          : nothing;
    return html`<div class="row ${row.module}" data-connector=${row.connector}>
      ${this._button(row.left, "left")}${middle}${this._button(row.right, "right")}
    </div>`;
  }

  render() {
    const model = this.model;
    if (!model) return nothing;
    return html`<div class="device">${rows(model, this.page).map((row) => this._row(row, model))}</div>`;
  }

  static styles = css`
    .device {
      display: inline-flex;
      flex-direction: column;
      gap: 6px;
      padding: 10px;
      border-radius: 12px;
      background: #1b1b1b;
      width: 320px;
    }
    .row {
      display: flex;
      gap: 6px;
      height: 64px;
    }
    .row.display {
      height: 120px;
    }
    .button {
      flex: 1;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      border-radius: 6px;
      background: #2c2c2c;
      color: #fff;
      font-size: 12px;
      overflow: hidden;
    }
    .display .button {
      flex: 0 0 48px;
    }
    .button img {
      max-width: 60%;
      max-height: 60%;
    }
    .toplabel {
      font-size: 10px;
      opacity: 0.7;
    }
    .screen {
      flex: 1;
      position: relative;
      container-type: inline-size;
      background: #000;
      color: #fff;
      border-radius: 4px;
      overflow: hidden;
    }
    .item {
      position: absolute;
      white-space: nowrap;
      overflow: hidden;
      line-height: 1.1;
    }
    .unknown {
      flex: 2;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--error-color, #db4437);
      font-size: 12px;
    }
  `;
}

if (!customElements.get("bp-device-preview")) customElements.define("bp-device-preview", BpDevicePreview);
