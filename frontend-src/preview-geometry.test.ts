import { describe, expect, it } from "vitest";
import reference from "../tests/fixtures/preview/reference_3.1.9-V2.json";
import { itemStyle, itemText, itemsOn, rows, svgSrc } from "./preview-geometry";
import type { PageModel, PreviewButton } from "./types";

const model = reference as PageModel;

const button = (buttonid: string, page: number, label = ""): PreviewButton => ({
  buttonid,
  position: Number(buttonid.split("-")[0]),
  page,
  label,
  toplabel: "",
  svg: "",
});

describe("rows", () => {
  it("lays out the captured reference device", () => {
    const result = rows(model, 1);
    expect(result.map((r) => r.module)).toEqual(["none", "display", "bar", "bar"]);
    expect(result[1].left?.buttonid).toBe("3-0");
    expect(result[1].right?.buttonid).toBe("4-0");
    expect(result[0].left).toBeUndefined();
    expect(result[2].left).toBeUndefined();
  });

  it("keeps page 0 buttons on every page and prefers a page's own button", () => {
    const m: PageModel = {
      connectors: [1],
      items: [],
      buttons: [button("1-0", 0, "every"), button("1-2", 2, "own"), button("2-2", 2, "two")],
    };
    expect(rows(m, 1)[0].left?.label).toBe("every");
    expect(rows(m, 1)[0].right).toBeUndefined();
    expect(rows(m, 2)[0].left?.label).toBe("own");
    expect(rows(m, 2)[0].right?.label).toBe("two");
  });

  it("marks module types it does not know", () => {
    expect(rows({ connectors: [7], items: [], buttons: [] }, 1)[0].module).toBe("unknown");
  });
});

describe("items", () => {
  it("shows Home items on Home only, page 0 items everywhere", () => {
    const m: PageModel = { ...model, items: [...model.items, { ...model.items[0], displayitemid: "x", page: 0 }] };
    expect(itemsOn(m, 1).map((i) => i.displayitemid)).toEqual(["0", "x"]);
    expect(itemsOn(m, 2).map((i) => i.displayitemid)).toEqual(["x"]);
  });

  it("sizes text above 5 like size 5, scaled", () => {
    expect(itemStyle({ ...model.items[0], fontsize: 10 })["font-size"]).toBe("42.5cqw");
  });

  it("positions in % of the screen", () => {
    expect(itemStyle({ ...model.items[0], x: 10, y: 50, width: 40 })).toEqual({
      left: "10%",
      top: "50%",
      width: "40%",
      "font-size": "21.25cqw",
    });
  });

  it("joins label, value and unit", () => {
    expect(itemText(model.items[0]).trimStart()).toBe("07:05"); // centred with spaces
    expect(itemText({ ...model.items[0], label: "Temp", value: "21.5", unit: "°C" })).toBe("Temp 21.5 °C");
  });
});

describe("svgSrc", () => {
  const decode = (src: string) => decodeURIComponent(src.replace("data:image/svg+xml,", ""));

  it("adds the SVG namespace the device's icons leave out, so an image shows them", () => {
    const icon = model.buttons[0].svg;
    expect(icon).not.toContain("xmlns");
    expect(decode(svgSrc(icon))).toBe(icon.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" '));
  });

  it("keeps an icon that has a namespace as it is", () => {
    const icon = '<svg xmlns="http://www.w3.org/2000/svg" a="1"/>';
    expect(svgSrc(icon)).toBe(`data:image/svg+xml,${encodeURIComponent(icon)}`);
  });
});
