import { appliquerTaux, depuisCentimes, equivalentEuros, formaterMontant, somme, versCentimes, versEuros } from "./montants";

test("lecture des saisies", () => {
  expect(versCentimes("125 000")).toBe(12500000n);
  expect(versCentimes("12500,5")).toBe(1250050n);
  expect(versCentimes("-2700")).toBe(-270000n);
  expect(versCentimes("12.345")).toBeNull(); // 3 décimales refusées
  expect(versCentimes("abc")).toBeNull();
});

test("aucune erreur d'arrondi binaire", () => {
  expect(depuisCentimes(versCentimes("0.1")! + versCentimes("0.2")!)).toBe("0.30");
  expect(somme(["215495", "145410", "145410"])).toBe(50631500n); // compte rendu n°1 : 506 315
});

test("affichage en FCFA et en euros", () => {
  expect(formaterMontant("3221158.00")).toBe("3 221 158 FCFA");
  expect(formaterMontant("-428033.00")).toBe("−428 033 FCFA");
  expect(formaterMontant("236.60", "EUR")).toBe("236,60 €");
  expect(formaterMontant(null)).toBe("—");
});

test("commission : 20 % arrondis à l'unité inférieure, comme la conciergerie", () => {
  expect(appliquerTaux(versCentimes("422458")!, "0.20")).toBe(versCentimes("84491")); // 84 491,6 → 84 491
  expect(appliquerTaux(versCentimes("-5000")!, "0.20")).toBe(0n); // pas de commission sans bénéfice
});

test("équivalent en euros à la parité fixe", () => {
  expect(versEuros(65595700n)).toBe(100000n); // 655 957 FCFA = 1 000,00 €
  expect(versEuros(322115800n)).toBe(491062n); // 3 221 158 FCFA = 4 910,62 €
  expect(versEuros(-79984100n)).toBe(-121935n);
  expect(equivalentEuros("3221158.00")).toBe("≈ 4 911 €");
  expect(equivalentEuros("-3997500")).toBe("≈ −6 094 €");
  expect(equivalentEuros("100")).toBe("≈ 0 €");
  expect(equivalentEuros(null)).toBeNull();
});
