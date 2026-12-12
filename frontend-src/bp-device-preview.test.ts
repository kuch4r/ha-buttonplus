// @vitest-environment happy-dom
import { afterEach, expect, it } from "vitest";
import reference from "../tests/fixtures/preview/reference_3.1.9-V2.json";
import "./bp-device-preview";
import type { BpDevicePreview } from "./bp-device-preview";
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
