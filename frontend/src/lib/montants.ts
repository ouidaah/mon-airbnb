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

// Équivalent en euros : parité fixe du franc CFA, 1 € = 655,957 FCFA. Affichage seulement (calculs en FCFA).
const PARITE_MILLIEMES = 655957n; // 655,957 × 1000

/** Centimes de FCFA → centimes d'euro, arrondi au plus proche (moitié vers l'extérieur). */
export function versEuros(centimesXof: bigint): bigint {
  const numerateur = (centimesXof < 0n ? -centimesXof : centimesXof) * 1000n;
  const arrondi = (2n * numerateur + PARITE_MILLIEMES) / (2n * PARITE_MILLIEMES);
  return centimesXof < 0n ? -arrondi : arrondi;
}

/** "3221158.00" → "≈ 4 911 €" (arrondi à l'euro) ; null si le montant est illisible. */
export function equivalentEuros(valeur: string | null | undefined): string | null {
  const c = valeur == null || valeur === "" ? null : versCentimes(valeur);
  if (c === null) return null;
  const centimes = versEuros(c);
  const negatif = centimes < 0n;
  const euros = ((negatif ? -centimes : centimes) + 50n) / 100n;
  const texte = euros.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ESPACE_FINE);
  return `≈ ${negatif && euros !== 0n ? "−" : ""}${texte} €`;
}

/** Mise en forme pendant la saisie : "20000" → "20 000", "12500,5" → "12 500,5". Garde ce qui est illisible tel quel. */
export function formaterSaisie(saisie: string): string {
  const texte = saisie.replace(/[\s  ]/g, "").replace(".", ",");
  const m = /^(\d*)(,\d{0,2})?$/.exec(texte);
  if (!m) return saisie;
  return m[1].replace(/\B(?=(\d{3})+(?!\d))/g, " ") + (m[2] ?? "");
}
