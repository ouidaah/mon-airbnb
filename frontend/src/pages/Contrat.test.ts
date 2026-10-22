import { pourcent, tauxDepuisPourcent } from "./Contrat";

test("conversions de taux exactes, sans flottants", () => {
  expect(pourcent("0.2000")).toBe("20");
  expect(pourcent("0.1250")).toBe("12,5");
  expect(tauxDepuisPourcent("20")).toBe("0.2000");
  expect(tauxDepuisPourcent("12,5")).toBe("0.1250");
  expect(tauxDepuisPourcent("100")).toBe("1.0000");
  expect(tauxDepuisPourcent("120")).toBeNull();
  expect(tauxDepuisPourcent("abc")).toBeNull();
});
