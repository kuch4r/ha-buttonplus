import { describe, expect, it } from "vitest";
import defaults from "../tests/fixtures/settings/default.json";
import { buttonPositions, navigationWith, problemText, statusSummary, withBrightness, withGeneral } from "./general";
import type { DeviceStatus, Settings } from "./types";

const settings = defaults as Settings;
const positions = buttonPositions([0, 3, 1, 1]);

it("lists the buttons of the captured layout", () => {
  expect(positions).toEqual([3, 4, 5, 6, 7, 8]);
});

it("changes general settings and keeps the rest", () => {
  const changed = withBrightness(withGeneral(settings, { inactivity_timeout: 60 }), { night_off: true });
  expect(changed.general.inactivity_timeout).toBe(60);
  expect(changed.general.brightness).toEqual({ ...settings.general.brightness, night_off: true });
  expect(changed.home).toBe(settings.home);
  expect(settings.general.inactivity_timeout).toBe(30);
});

describe("navigationWith", () => {
  const unset = { previous: null, next: null };

  it("fills the other side with the neighbour on the same module", () => {
    expect(navigationWith(unset, "previous", 5, positions)).toEqual({ previous: 5, next: 6 });
    expect(navigationWith(unset, "next", 8, positions)).toEqual({ previous: 7, next: 8 });
  });

  it("keeps the other side when it is a different button", () => {
    expect(navigationWith({ previous: 5, next: 6 }, "next", 8, positions)).toEqual({ previous: 5, next: 8 });
  });

  it("moves the other side away when both would be the same button", () => {
    expect(navigationWith({ previous: 5, next: 6 }, "previous", 6, positions)).toEqual({ previous: 6, next: 5 });
  });

  it("resets both to the screen buttons", () => {
    expect(navigationWith({ previous: 5, next: 6 }, "next", null, positions)).toEqual(unset);
  });
});

it("explains known problems", () => {
  expect(problemText({ code: "nav_button_missing", ref: "general/navigation" })).toMatch(/navigation button/);
  expect(problemText({ code: "new_code", ref: "home" })).toBe("new_code (home)");
});

describe("statusSummary", () => {
  const live: DeviceStatus = { state: "live", online: true, revision: 2, applied_revision: 2, problems: [], warnings: [] };

  it.each<[Partial<DeviceStatus>, string, RegExp]>([
    [{}, "ok", /up to date/],
    [{ online: false }, "error", /Offline/],
    [{ state: "detached" }, "warning", /Detached/],
    [{ state: "applying" }, "warning", /Applying/],
    [{ applied_revision: 1 }, "warning", /not on the device/],
    [{ applied_revision: null }, "warning", /not on the device/],
  ])("%o", (patch, level, text) => {
    const summary = statusSummary({ ...live, ...patch });
    expect(summary.level).toBe(level);
    expect(summary.text).toMatch(text);
  });
});
