import { describe, expect, it } from "vitest";
import { treeGuides } from "./tree";
import type { Entity } from "./types";

const node = (code: string): Entity => ({
  code,
  name: code,
  type: "branche",
  parent_code: null,
  depth: code.split("-").length - 1,
  is_active: true,
  address: null,
  phone: null,
  manager_name: null,
  created_at: "2026-12-20T00:00:00Z",
});

describe("treeGuides", () => {
  it("dessine les traits │ ├ └ selon la place de chaque entité", () => {
    const list = ["SM01", "SM01-SN", "SM01-SN-BM01", "SM01-SN-BM01-B01", "SM01-SN-BM01-B01-S01", "SM01-SN-BM01-B02", "SM01-GN"].map(node);
    const guides = treeGuides(list);
    expect(guides.get("SM01")).toEqual([]);
    expect(guides.get("SM01-SN")).toEqual(["tee"]);
    expect(guides.get("SM01-SN-BM01")).toEqual(["pipe", "elbow"]);
    expect(guides.get("SM01-SN-BM01-B01")).toEqual(["pipe", "blank", "tee"]);
    expect(guides.get("SM01-SN-BM01-B01-S01")).toEqual(["pipe", "blank", "pipe", "elbow"]);
    expect(guides.get("SM01-SN-BM01-B02")).toEqual(["pipe", "blank", "elbow"]);
    expect(guides.get("SM01-GN")).toEqual(["elbow"]);
  });

  it("part du niveau le plus haut visible pour une personne rattachée à une branche", () => {
    const guides = treeGuides(["SM01-SN-BM01-B01", "SM01-SN-BM01-B01-S01", "SM01-SN-BM01-B01-S02"].map(node));
    expect(guides.get("SM01-SN-BM01-B01")).toEqual([]);
    expect(guides.get("SM01-SN-BM01-B01-S01")).toEqual(["tee"]);
    expect(guides.get("SM01-SN-BM01-B01-S02")).toEqual(["elbow"]);
  });
});
