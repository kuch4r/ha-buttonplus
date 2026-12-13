// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import reference from "../tests/fixtures/preview/reference_3.1.9-V2.json";
import "./bp-device-preview";
import { ledStyle, type BpDevicePreview, type WidgetGeometry } from "./bp-device-preview";
import type { PageModel } from "./types";

const model = reference as PageModel;

async function mount(page = 1): Promise<ShadowRoot> {
  const el = document.createElement("bp-device-preview") as BpDevicePreview;
  el.model = model;
  el.page = page;
  document.body.append(el);
  await el.updateComplete;
  return el.shadowRoot!;
}

afterEach(() => document.body.replaceChildren());

it("renders the captured layout: display row and two button bars", async () => {
  const root = await mount();
  expect([...root.querySelectorAll(".row")].map((r) => r.className)).toEqual(["row display", "row bar", "row bar"]);
  expect(root.querySelectorAll(".row.bar .button")).toHaveLength(4);
});

it("draws the clock on Home and the arrows beside the screen", async () => {
  const root = await mount();
  expect(root.querySelector(".screen .item")?.textContent?.trim()).toBe("07:05");
  const arrows = root.querySelectorAll<HTMLImageElement>(".row.display .button img");
  expect(arrows).toHaveLength(2);
  expect(arrows[0].getAttribute("src")).toMatch(/^data:image\/svg\+xml,%3Csvg/);
  expect(root.querySelector(".row.display .left")?.getAttribute("data-buttonid")).toBe("3-0");
});

it("hides Home items on another page but keeps the arrows", async () => {
  const root = await mount(2);
  expect(root.querySelector(".screen .item")).toBeNull();
  expect(root.querySelectorAll(".row.display .button img")).toHaveLength(2);
});

it("renders nothing without a model", async () => {
  const el = document.createElement("bp-device-preview") as BpDevicePreview;
  document.body.append(el);
  await el.updateComplete;
  expect(el.shadowRoot!.querySelector(".device")).toBeNull();
});

it("shows lit LEDs: front as an edge, wall as a glow", () => {
  const button = { buttonid: "5-1", position: 5, page: 1, label: "", toplabel: "", svg: "" };
  expect(ledStyle({ ...button, leds: { front: "#FF8000", wall: "#000000" } })).toEqual({
    "border-bottom": "4px solid #FF8000",
  });
  expect(ledStyle({ ...button, leds: { wall: "#0000FF" } })).toEqual({ "box-shadow": "0 0 10px 2px #0000FF" });
  expect(ledStyle(button)).toEqual({});
  expect(ledStyle(undefined)).toEqual({});
});

async function mountEditable(m: PageModel = model) {
  const el = document.createElement("bp-device-preview") as BpDevicePreview;
  el.model = m;
  el.editable = true;
  document.body.append(el);
  await el.updateComplete;
  const root = el.shadowRoot!;
  const screen = root.querySelector(".screen") as HTMLElement;
  screen.getBoundingClientRect = () => ({ width: 200, height: 100 }) as DOMRect;
  const events: WidgetGeometry[] = [];
  el.addEventListener("widget-changed", (e) => events.push((e as CustomEvent<WidgetGeometry>).detail));
  const pointer = (type: string, [x, y]: [number, number]) =>
    new PointerEvent(type, { clientX: x, clientY: y, bubbles: true, composed: true });
  const drag = async (target: Element, from: [number, number], to: [number, number]) => {
    target.dispatchEvent(pointer("pointerdown", from));
    window.dispatchEvent(pointer("pointermove", to));
    await el.updateComplete;
    const during = root.querySelector(".item")!.getAttribute("style");
    window.dispatchEvent(pointer("pointerup", to));
    await el.updateComplete;
    return during;
  };
  return { el, root, events, drag };
}

it("drags a Home widget, snapping to 5 % of the screen", async () => {
  const { root, events, drag } = await mountEditable();
  const during = await drag(root.querySelector(".item.editable")!, [100, 10], [100, 32]);
  expect(during).toMatch(/top: 20%/);
  expect(events).toEqual([{ id: "clock", x: 0, y: 20, width: 100 }]);
});

it("resizes a Home widget from its right edge", async () => {
  const { root, events, drag } = await mountEditable();
  const during = await drag(root.querySelector(".item .handle")!, [198, 10], [137, 10]);
  expect(during).toMatch(/width: 70%/);
  expect(events).toEqual([{ id: "clock", x: 0, y: 0, width: 70 }]);
});

it("keeps a dragged widget on screen", async () => {
  const { root, events, drag } = await mountEditable();
  await drag(root.querySelector(".item")!, [100, 10], [100, 500]);
  expect(events).toEqual([{ id: "clock", x: 0, y: 50, width: 100 }]);
});

it("sends nothing for a click without movement, or when not editable", async () => {
  const { el, root, events, drag } = await mountEditable();
  await drag(root.querySelector(".item")!, [100, 10], [101, 11]);
  el.editable = false;
  await el.updateComplete;
  expect(root.querySelector(".item.editable, .handle")).toBeNull();
  await drag(root.querySelector(".item")!, [100, 10], [100, 40]);
  expect(events).toEqual([]);
});

it("marks overlapping Home widgets", async () => {
  const items = [
    { ...model.items[0], displayitemid: "0", slot: "home/a", width: 60, fontsize: 2 },
    { ...model.items[0], displayitemid: "1", slot: "home/b", x: 50, width: 50, fontsize: 2 },
    { ...model.items[0], displayitemid: "2", slot: "home/c", y: 50, width: 50, fontsize: 2 },
  ];
  const { root } = await mountEditable({ ...model, items });
  const clashing = [...root.querySelectorAll(".item.clash")].map((i) => i.getAttribute("data-itemid"));
  expect(clashing).toEqual(["0", "1"]);
});

it("moves and resizes a focused widget with the arrow keys", async () => {
  const { root, events } = await mountEditable();
  const item = root.querySelector<HTMLElement>(".item.editable")!;
  expect(item.tabIndex).toBe(0);
  const key = (k: string, shiftKey = false) =>
    item.dispatchEvent(new KeyboardEvent("keydown", { key: k, shiftKey, bubbles: true }));
  key("ArrowDown");
  item.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowLeft", altKey: true, bubbles: true }));
  key("ArrowShiftless");
  key("ArrowLeft", true);
  key("ArrowUp");
  expect(events).toEqual([
    { id: "clock", x: 0, y: 5, width: 100 },
    { id: "clock", x: 0, y: 0, width: 95 },
  ]);
});

it("selects a widget on a click without movement, or with Enter", async () => {
  const { el, root, drag } = await mountEditable();
  const selected: string[] = [];
  el.addEventListener("widget-selected", (e) => selected.push((e as CustomEvent<{ id: string }>).detail.id));
  const item = root.querySelector(".item.editable")!;
  await drag(item, [100, 10], [101, 11]);
  item.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  expect(selected).toEqual(["clock", "clock"]);
  expect(item.classList.contains("selected")).toBe(false);
  el.selected = "clock";
  await el.updateComplete;
  expect(root.querySelector(".item.editable")!.classList.contains("selected")).toBe(true);
});

it("selects any button of the layout, also one with nothing on it, when editable", async () => {
  const { el, root } = await mountEditable();
  const picked: number[] = [];
  el.addEventListener("button-selected", (e) => picked.push((e as CustomEvent<{ position: number }>).detail.position));
  const buttons = [...root.querySelectorAll<HTMLElement>(".button.selectable")];
  expect(buttons).toHaveLength(6);
  buttons[0].click();
  buttons[5].dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  expect(picked).toEqual([3, 8]);
  el.selectedButton = 8;
  await el.updateComplete;
  expect(root.querySelector(".button.selected")).toBe(root.querySelectorAll(".button")[5]);
  el.editable = false;
  await el.updateComplete;
  expect(root.querySelector(".button.selectable, .button.selected")).toBeNull();
});

it("draws an item's text as the device gets it: its leading spaces and nothing more", async () => {
  const root = await mount();
  expect(root.querySelector(".item .text")!.textContent).toBe(model.items[0].value);
});
