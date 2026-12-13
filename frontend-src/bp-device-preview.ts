import { LitElement, css, html, nothing } from "lit";
import { styleMap } from "lit/directives/style-map.js";
import {
  STEP,
  height,
  move,
  overflows,
  overlapping,
  resize,
  toPercent,
  widgetId,
  type Box,
} from "./home-geometry";
import { itemStyle, itemText, itemsOn, rows, svgSrc, type Row } from "./preview-geometry";
import type { PageModel, PreviewButton, PreviewItem } from "./types";

const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
};

export interface WidgetGeometry {
  id: string;
  x: number;
  y: number;
  width: number;
}

interface Drag {
  slot: string;
  mode: "move" | "resize";
  startX: number;
  startY: number;
  size: { width: number; height: number };
  origin: Box;
  box: Box;
}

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

/**
 * Draws the device as the page model describes it: modules top to bottom, screen items, button faces.
 * With `editable`, Home widgets can be dragged and resized from their right edge; on release a
 * `widget-changed` event carries the snapped geometry. A click without movement, Enter or Space
 * sends `widget-selected` with the widget's id; `selected` outlines that widget. Likewise a button
 * sends `button-selected` with its position, and `selectedButton` outlines it.
 */
export class BpDevicePreview extends LitElement {
  static properties = {
    model: { attribute: false },
    page: { type: Number },
    editable: { type: Boolean },
    selected: { attribute: false },
    selectedButton: { attribute: false },
    _drag: { state: true },
  };

  declare model?: PageModel;
  declare page: number;
  declare editable: boolean;
  declare selected?: string;
  declare selectedButton?: number;
  declare _drag?: Drag;

  constructor() {
    super();
    this.page = 1;
    this.editable = false;
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    this._stop();
  }

  private _start(e: PointerEvent, item: PreviewItem, mode: Drag["mode"]): void {
    if (!this.editable || widgetId(item.slot) === undefined || e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    const screen = this.renderRoot.querySelector(".screen")!.getBoundingClientRect();
    const origin = { x: item.x, y: item.y, width: item.width, fontsize: item.fontsize };
    this._drag = {
      slot: item.slot,
      mode,
      startX: e.clientX,
      startY: e.clientY,
      size: { width: screen.width, height: screen.height },
      origin,
      box: origin,
    };
    window.addEventListener("pointermove", this._onMove);
    window.addEventListener("pointerup", this._onUp);
    window.addEventListener("pointercancel", this._onCancel);
  }

  private _onMove = (e: PointerEvent): void => {
    const drag = this._drag;
    if (!drag) return;
    const dx = toPercent(e.clientX - drag.startX, drag.size.width);
    const dy = toPercent(e.clientY - drag.startY, drag.size.height);
    this._drag = { ...drag, box: drag.mode === "move" ? move(drag.origin, dx, dy) : resize(drag.origin, dx) };
  };

  private _onUp = (): void => {
    const drag = this._drag;
    this._stop();
    if (!drag) return;
    const { origin, box } = drag;
    if (box.x === origin.x && box.y === origin.y && box.width === origin.width) {
      this._select(drag.slot);
      return;
    }
    this._changedTo(drag.slot, box);
  };

  private _select(slot: string): void {
    const detail = { id: widgetId(slot)! };
    this.dispatchEvent(new CustomEvent("widget-selected", { detail, bubbles: true, composed: true }));
  }

  private _selectButton(position: number): void {
    const detail = { position };
    this.dispatchEvent(new CustomEvent("button-selected", { detail, bubbles: true, composed: true }));
  }

  private _buttonKey(e: KeyboardEvent, position: number): void {
    if ((e.key === "Enter" || e.key === " ") && !e.altKey && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      this._selectButton(position);
    }
  }

  private _onCancel = (): void => this._stop();

  /** Arrow keys move a focused widget by one step; with Shift, left/right resize it. */
  private _key(e: KeyboardEvent, item: PreviewItem): void {
    if ((e.key === "Enter" || e.key === " ") && !e.altKey && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      this._select(item.slot);
      return;
    }
    const [dx, dy] = ARROWS[e.key] ?? [];
    if (dx === undefined || dy === undefined || e.altKey || e.ctrlKey || e.metaKey) return;
    e.preventDefault();
    const box = e.shiftKey ? resize(item, dx * STEP) : move(item, dx * STEP, dy * STEP);
    if (box.x === item.x && box.y === item.y && box.width === item.width) return;
    this._changedTo(item.slot, box);
  }

  private _changedTo(slot: string, box: Box): void {
    const detail: WidgetGeometry = { id: widgetId(slot)!, x: box.x, y: box.y, width: box.width };
    this.dispatchEvent(new CustomEvent("widget-changed", { detail, bubbles: true, composed: true }));
  }

  private _stop(): void {
    this._drag = undefined;
    window.removeEventListener("pointermove", this._onMove);
    window.removeEventListener("pointerup", this._onUp);
    window.removeEventListener("pointercancel", this._onCancel);
  }

  /** Items on this page, the dragged one where the pointer has it. */
  private _items(model: PageModel): PreviewItem[] {
    const drag = this._drag;
    return itemsOn(model, this.page).map((item) => (drag?.slot === item.slot ? { ...item, ...drag.box } : item));
  }

  private _screen(model: PageModel) {
    const items = this._items(model);
    const home = items.filter((item) => widgetId(item.slot) !== undefined);
    const clashes = this.editable ? overlapping(home.map((item) => ({ ...item, id: item.slot }))) : new Set<string>();
    return html`<div class="screen">${items.map((item) => this._item(item, clashes))}</div>`;
  }

  private _item(item: PreviewItem, clashes: Set<string>) {
    const editable = this.editable && widgetId(item.slot) !== undefined;
    const style = editable ? { ...itemStyle(item), height: `${height(item.fontsize)}%` } : itemStyle(item);
    const classes = [
      "item",
      editable ? "editable" : "",
      clashes.has(item.slot) || (editable && overflows(item)) ? "clash" : "",
      this._drag?.slot === item.slot ? "dragging" : "",
      editable && this.selected === widgetId(item.slot) ? "selected" : "",
    ].filter(Boolean);
    return html`<div
      class=${classes.join(" ")}
      data-itemid=${item.displayitemid}
      style=${styleMap(style)}
      tabindex=${editable ? "0" : nothing}
      role=${editable ? "button" : nothing}
      aria-label=${editable
        ? `Widget ${widgetId(item.slot)}: Enter selects, arrows move, Shift+left/right resize`
        : nothing}
      @pointerdown=${editable ? (e: PointerEvent) => this._start(e, item, "move") : nothing}
      @keydown=${editable ? (e: KeyboardEvent) => this._key(e, item) : nothing}
    >
      <span class="text">${itemText(item)}</span>
      ${editable
        ? html`<span class="handle" @pointerdown=${(e: PointerEvent) => this._start(e, item, "resize")}></span>`
        : nothing}
    </div>`;
  }

  /** `position` is the slot's place on the layout, so a button with nothing on it can be picked too. */
  private _button(button: PreviewButton | undefined, side: "left" | "right", position: number) {
    const leds = ledStyle(button);
    const selectable = this.editable;
    const selected = selectable && this.selectedButton === position;
    return html`<div
      class="button ${side}${selectable ? " selectable" : ""}${selected ? " selected" : ""}"
      data-buttonid=${button?.buttonid ?? nothing}
      style=${styleMap(leds)}
      tabindex=${selectable ? "0" : nothing}
      role=${selectable ? "button" : nothing}
      aria-label=${selectable ? `Button ${position}` : nothing}
      @click=${selectable ? () => this._selectButton(position) : nothing}
      @keydown=${selectable ? (e: KeyboardEvent) => this._buttonKey(e, position) : nothing}
    >
      ${button?.toplabel ? html`<span class="toplabel">${button.toplabel}</span>` : nothing}
      ${button?.svg ? html`<img alt="" src=${svgSrc(button.svg)} />` : nothing}
      ${button?.label ? html`<span class="label">${button.label}</span>` : nothing}
    </div>`;
  }

  private _row(row: Row, model: PageModel) {
    if (row.module === "none") return nothing;
    const middle =
      row.module === "display"
        ? this._screen(model)
        : row.module === "unknown"
          ? html`<div class="unknown">Unknown module</div>`
          : nothing;
    return html`<div class="row ${row.module}" data-connector=${row.connector}>
      ${this._button(row.left, "left", 2 * row.connector - 1)}${middle}${this._button(
        row.right,
        "right",
        2 * row.connector,
      )}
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
    .button.selectable {
      cursor: pointer;
    }
    .button.selected {
      outline: 2px solid var(--primary-color, #03a9f4);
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
    .text {
      white-space: pre;
    }
    .item.editable {
      cursor: move;
      outline: 1px dashed rgba(255, 255, 255, 0.4);
      outline-offset: -1px;
      touch-action: none;
      user-select: none;
    }
    .item.selected {
      outline: 2px solid var(--primary-color, #03a9f4);
    }
    .item.dragging {
      outline-style: solid;
      outline-color: var(--primary-color, #03a9f4);
    }
    .item.clash {
      outline: 2px solid var(--error-color, #db4437);
    }
    .handle {
      position: absolute;
      top: 0;
      right: 0;
      bottom: 0;
      width: 6px;
      cursor: ew-resize;
      background: rgba(255, 255, 255, 0.3);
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
