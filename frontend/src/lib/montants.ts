// Montants : manipulés en centimes entiers (BigInt), jamais en nombres à virgule flottante.

const ESPACE_FINE = " ";

/** "12 500,50" ou "12500.5" → 1250050n ; null si invalide. */
export function versCentimes(saisie: string | null | undefined): bigint | null {
  if (saisie == null) return null;
  const texte = saisie.replace(/[\s  ]/g, "").replace(",", ".");
  const m = /^(-)?(\d+)(?:\.(\d{1,2}))?$/.exec(texte);
  if (!m) return null;
  const centimes = BigInt(m[2]) * 100n + BigInt((m[3] ?? "").padEnd(2, "0") || "0");
  return m[1] ? -centimes : centimes;
}

/** 1250050n → "12500.50" (format attendu par l'API). */
export function depuisCentimes(c: bigint): string {
  const negatif = c < 0n;
  const abs = negatif ? -c : c;
  return `${negatif ? "-" : ""}${abs / 100n}.${(abs % 100n).toString().padStart(2, "0")}`;
}

/** Texte de l'API ("3221158.00") → "3 221 158 FCFA" ; les décimales ne sont affichées que si utiles. */
export function formaterMontant(valeur: string | null | undefined, devise = "XOF"): string {
  if (valeur == null || valeur === "") return "—";
  const c = versCentimes(valeur);
  if (c === null) return valeur;
  const negatif = c < 0n;
  const abs = negatif ? -c : c;
  const entier = (abs / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ESPACE_FINE);
  const decimales = abs % 100n;
  const avecDecimales = devise !== "XOF" || decimales !== 0n;
  const texte = avecDecimales ? `${entier},${decimales.toString().padStart(2, "0")}` : entier;
  const symbole = devise === "XOF" ? "FCFA" : devise === "EUR" ? "€" : devise;
  return `${negatif ? "−" : ""}${texte} ${symbole}`;
}

export function somme(valeurs: (string | null | undefined)[]): bigint {
  return valeurs.reduce<bigint>((total, v) => total + (versCentimes(v ?? "0") ?? 0n), 0n);
}

/** Commission indicative : taux "0.20" appliqué à des centimes, arrondi à l'unité inférieure (comme la conciergerie). */
export function appliquerTaux(centimes: bigint, taux: string): bigint {
  const m = /^(\d+)(?:\.(\d{1,4}))?$/.exec(taux.trim());
  if (!m || centimes <= 0n) return 0n;
  const pointsDeBase = BigInt(m[1]) * 10000n + BigInt((m[2] ?? "").padEnd(4, "0"));
  return ((centimes * pointsDeBase) / 10000n / 100n) * 100n;
}
