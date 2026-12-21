import { describe, expect, it } from "vitest";
import { en } from "../i18n/en";
import { fr } from "../i18n/fr";
import { roleName } from "./roleName";

describe("roleName", () => {
  it("traduit un rôle fourni qui a gardé son nom", () => {
    expect(roleName(en, { code: "gerant", name: "Gérant de branche" })).toBe("Branch manager");
    expect(roleName(fr, { code: "gerant", name: "Gérant de branche" })).toBe("Gérant de branche");
  });

  it("garde le nom choisi par l'organisation", () => {
    expect(roleName(en, { code: "gerant", name: "Chef de branche" })).toBe("Chef de branche");
    expect(roleName(en, { code: "adjoint", name: "Adjoint" })).toBe("Adjoint");
  });
});
