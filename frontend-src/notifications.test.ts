import { describe, expect, it } from "vitest";
import defaults from "../tests/fixtures/settings/default.json";
import {
  addRule,
  moveRule,
  newRuleId,
  patchRule,
  removeRule,
  ruleById,
  triggerOfKind,
  withButton,
} from "./notifications";
import type { Settings } from "./types";

const base = defaults as Settings;
const ids = (s: Settings) => s.general.notifications.map((r) => r.id);

describe("rules", () => {
  it("adds a valid lowest-priority rule with a free id", () => {
    const one = addRule(base);
    expect(one.general.notifications).toEqual([
      {
        id: "rule_1",
        trigger: { kind: "update" },
        color: "#FF0000",
        sides: ["wall"],
        buttons: [],
        clear: "auto",
        text: "",
      },
    ]);
    const three = addRule(patchRule(addRule(one), "rule_1", { id: "x" }));
    expect(ids(three)).toEqual(["x", "rule_2", "rule_1"]);
    expect(newRuleId(three.general.notifications)).toBe("rule_3");
    expect(base.general.notifications).toEqual([]);
  });

  it("patches, finds and removes a rule by id", () => {
    const s = addRule(addRule(base));
    const patched = patchRule(s, "rule_2", { text: "Door open" });
    expect(ruleById(patched, "rule_2")!.text).toBe("Door open");
    expect(ruleById(patched, "rule_1")!.text).toBe("");
    expect(ids(removeRule(patched, "rule_1"))).toEqual(["rule_2"]);
  });

  it("moves a rule up or down and stops at the ends", () => {
    const s = addRule(addRule(addRule(base)));
    expect(ids(moveRule(s, "rule_3", -1))).toEqual(["rule_1", "rule_3", "rule_2"]);
    expect(ids(moveRule(s, "rule_1", 1))).toEqual(["rule_2", "rule_1", "rule_3"]);
    expect(moveRule(s, "rule_1", -1)).toBe(s);
    expect(moveRule(s, "rule_3", 1)).toBe(s);
    expect(moveRule(s, "nope", 1)).toBe(s);
  });
});

describe("triggerOfKind", () => {
  it("drops the fields of update and notification triggers", () => {
    expect(triggerOfKind({ kind: "above", entity: "sensor.co2", attribute: "", value: 1000 }, "update")).toEqual({
      kind: "update",
    });
  });

  it("gives condition kinds their fields, keeping the entity", () => {
    expect(triggerOfKind({ kind: "notification" }, "above")).toEqual({
      kind: "above",
      entity: "",
      attribute: "",
      value: NaN,
    });
    expect(triggerOfKind({ kind: "on", entity: "binary_sensor.door", attribute: "" }, "equals")).toEqual({
      kind: "equals",
      entity: "binary_sensor.door",
      attribute: "",
      value: "",
    });
  });
});

it("ticks and unticks buttons in order", () => {
  expect(withButton([7, 3], 5, true)).toEqual([3, 5, 7]);
  expect(withButton([3, 5], 3, false)).toEqual([5]);
  expect(withButton([3], 3, true)).toEqual([3]);
});
