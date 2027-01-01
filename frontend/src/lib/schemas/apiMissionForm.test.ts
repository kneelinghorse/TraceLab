// ABOUTME: Pins that the create-mission form measures text length the way the API does.
// ABOUTME: The two disagreed for emoji until the schema library began counting characters.

import { describe, expect, it } from "vitest";

import { apiMissionFormSchema } from "./apiMissionForm";

// The API limits a title to 3-255 characters and an objective to at least 10
// (app/schemas/mission.py), and it counts characters. The schema library used to count
// UTF-16 units, so an emoji counted twice: the form let through a two-character title the
// API then refused, and refused a 200-emoji title the API accepts. From zod 4.6 the form
// counts characters too. These cases fail on the older release.
const valid = {
  mission_id: "M-1",
  title: "A title",
  objective: "Ten characters or more.",
  success_criteria: ["one"],
  project_id: "00000000-0000-4000-8000-000000000001",
};

function refusedFields(over: Record<string, unknown>): string[] {
  const result = apiMissionFormSchema.safeParse({ ...valid, ...over });
  return result.success ? [] : result.error.issues.map((issue) => issue.path.join("."));
}

describe("the create-mission form counts length the way the API does", () => {
  it("accepts the baseline mission", () => {
    expect(refusedFields({})).toEqual([]);
  });

  it("refuses a two-character title even when one character is an emoji", () => {
    expect(refusedFields({ title: "a🙂" })).toEqual(["title"]);
    expect(refusedFields({ title: "🙂🙂" })).toEqual(["title"]);
    expect(refusedFields({ title: "ab🙂" })).toEqual([]);
  });

  it("allows a title of 255 emoji and refuses 256", () => {
    expect(refusedFields({ title: "🙂".repeat(255) })).toEqual([]);
    expect(refusedFields({ title: "🙂".repeat(256) })).toEqual(["title"]);
  });

  it("refuses an objective of eight characters that is ten UTF-16 units long", () => {
    expect(refusedFields({ objective: "Étude 🙂🙂" })).toEqual(["objective"]);
  });

  it("accepts an objective of exactly ten emoji", () => {
    expect(refusedFields({ objective: "🙂".repeat(10) })).toEqual([]);
  });
});
