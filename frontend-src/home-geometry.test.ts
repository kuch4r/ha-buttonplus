import { describe, expect, it } from "vitest";
import { STEP, height, move, overflows, overlapping, overlaps, resize, snap, toPercent, widgetId, withDraftGeometry, type HomeWidget } from "./home-geometry";

const widget = (id: string, x: number, y: number, width: number, fontsize: number): HomeWidget => ({
  id,
  source: "entity",
  x,
  y,
  width,
  fontsize,
  align: "left",
  options: {},
});

describe("snap", () => {
  it("rounds to the 5 % step", () => {
    expect([0, 2.4, 2.5, 7.6, 98].map((v) => snap(v))).toEqual([0, 0, 5, 10, 100]);
    expect(STEP).toBe(5);
  });
});

describe("move", () => {
  it("snaps the new position", () => {
    expect(move(widget("a", 0, 0, 50, 2), 12, 3)).toMatchObject({ x: 10, y: 5 });
  });

  it("snaps an unaligned widget once it moves", () => {
    expect(move(widget("a", 3, 7, 50, 2), 0, 0)).toMatchObject({ x: 5, y: 5 });
  });

  it("keeps it on the screen", () => {
    expect(move(widget("a", 40, 60, 50, 2), 30, 40)).toMatchObject({ x: 50, y: 80 });
    expect(move(widget("a", 10, 10, 50, 2), -30, -40)).toMatchObject({ x: 0, y: 0 });
  });

  it("pins a widget taller than the screen to the top", () => {
    expect(move(widget("a", 0, 0, 100, 10), 20, 20)).toMatchObject({ x: 0, y: 0 });
  });

  it("keeps the other fields", () => {
    const w = { ...widget("clock", 0, 0, 50, 2), source: "clock", options: { format: "time" } };
    expect(move(w, 10, 10)).toEqual({ ...w, x: 10, y: 10 });
  });
});

describe("resize", () => {
  it("snaps the width", () => {
    expect(resize(widget("a", 0, 0, 50, 2), 8).width).toBe(60);
  });

  it("stays at least one step wide and inside the screen", () => {
    expect(resize(widget("a", 0, 0, 10, 2), -40).width).toBe(STEP);
    expect(resize(widget("a", 30, 0, 50, 2), 40).width).toBe(70);
  });
});

describe("overflow and overlap", () => {
  it("uses 10 % height per font size step, like the backend", () => {
    expect(height(5)).toBe(50);
    expect(overflows(widget("a", 0, 60, 100, 4))).toBe(false);
    expect(overflows(widget("a", 0, 70, 100, 4))).toBe(true);
    expect(overflows(widget("a", 60, 0, 50, 1))).toBe(true);
  });

  it("matches the reference layout: size 5 over size 4 do not overlap", () => {
    expect(overlaps(widget("a", 0, 0, 100, 5), widget("b", 0, 50, 100, 4))).toBe(false);
    expect(overlaps(widget("a", 0, 0, 100, 5), widget("b", 0, 45, 100, 4))).toBe(true);
  });

  it("touching edges do not overlap", () => {
    expect(overlaps(widget("a", 0, 0, 50, 2), widget("b", 50, 0, 50, 2))).toBe(false);
  });

  it("lists every widget involved", () => {
    const widgets = [widget("a", 0, 0, 60, 2), widget("b", 50, 0, 50, 2), widget("c", 0, 50, 100, 2)];
    expect(overlapping(widgets)).toEqual(new Set(["a", "b"]));
    expect(overlapping([])).toEqual(new Set());
  });
});

describe("toPercent", () => {
  it("converts pixels to percent of the screen", () => {
    expect(toPercent(55, 220)).toBe(25);
    expect(toPercent(10, 0)).toBe(0);
  });
});

describe("draft geometry in the preview", () => {
  it("moves Home items to the draft's place and leaves others alone", () => {
    const item = { displayitemid: "0", page: 1, x: 0, y: 0, width: 100, fontsize: 5 };
    const texts = { label: "", unit: "", value: "" };
    const model = {
      connectors: [],
      buttons: [],
      items: [
        { ...item, ...texts, slot: "home/a" },
        { ...item, ...texts, slot: "other/a" },
      ],
    };
    const out = withDraftGeometry(model, [widget("a", 10, 20, 30, 2)]);
    expect(out.items.map(({ x, y, width, fontsize }) => [x, y, width, fontsize])).toEqual([
      [10, 20, 30, 5],
      [0, 0, 100, 5],
    ]);
    expect(widgetId("home/a")).toBe("a");
    expect(widgetId("other/a")).toBeUndefined();
  });

  it("drops the centring spaces of a resized widget until Apply", () => {
    const item = { displayitemid: "0", page: 1, x: 0, y: 0, width: 100, fontsize: 5, label: "", unit: "" };
    const model = { connectors: [], buttons: [], items: [{ ...item, slot: "home/a", value: "    07:05" }] };
    expect(withDraftGeometry(model, [widget("a", 10, 0, 100, 5)]).items[0].value).toBe("    07:05");
    expect(withDraftGeometry(model, [widget("a", 0, 0, 50, 5)]).items[0].value).toBe("07:05");
  });
});
