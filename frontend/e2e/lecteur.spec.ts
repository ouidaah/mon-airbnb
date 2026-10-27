// Sprint 9 : parcours d'un cabinet en lecture seule, sur iPhone (WebKit), contre la vraie API.
import { createHmac } from "node:crypto";
import { expect, type Page, test } from "@playwright/test";

const MOT_DE_PASSE = process.env.E2E_MOT_DE_PASSE ?? "";
const SECRET_TOTP = "KRSXG5CTMVRXEZLUKRSXG5CTMVRXEZLU"; // même valeur que backend/tests/preparer_e2e.py

/** Code TOTP (RFC 6238 : 6 chiffres, 30 s, SHA-1), comme l'application Authenticator du cabinet. */
function codeTotp(secret: string, decalage = 0): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...secret].map((c) => alphabet.indexOf(c).toString(2).padStart(5, "0")).join("");
  const cle = Buffer.from(bits.match(/.{8}/g)!.map((o) => parseInt(o, 2)));
  const compteur = Buffer.alloc(8);
  compteur.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + decalage));
  const h = createHmac("sha1", cle).update(compteur).digest();
  const valeur = h.readUInt32BE(h[h.length - 1] & 0x0f) & 0x7fffffff;
  return String(valeur % 1_000_000).padStart(6, "0");
}

async function seConnecterCommeCabinet(page: Page) {
  await page.goto("/");
  await page.getByLabel("Identifiant").fill("cabinet");
  await page.getByLabel("Mot de passe").fill(MOT_DE_PASSE);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("alert")).toContainText("code à 6 chiffres");
  await page.getByLabel("Code à 6 chiffres").fill(codeTotp(SECRET_TOTP));
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("status")).toContainText("Accès en lecture seule — Cabinet de test");
}

test("cabinet : consultation en lecture seule, sans saisie ni données privées", async ({ page }) => {
  await seConnecterCommeCabinet(page);

  for (const chemin of ["/", "/tableau", "/comptes-rendus", "/depenses", "/reservations", "/anomalies", "/contrat",
    "/regularisation", "/exports", "/parametres"]) {
    await page.goto(chemin);
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
    const debord = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(debord, `débordement horizontal sur ${chemin}`).toBeLessThanOrEqual(0);
  }

  await page.goto("/comptes-rendus");
  await expect(page.getByRole("link", { name: "+ Saisir" })).toHaveCount(0);
  await page.goto("/presence");
  await expect(page).toHaveURL(/\/$/);

  // L'interface masque les boutons, mais c'est l'API qui refuse : on le vérifie directement
  const refus = await page.evaluate(async () => {
    const session = await (await fetch("/api/auth/session")).json();
    const r = await fetch("/api/fournisseurs", {
      method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrf_token },
      body: JSON.stringify({ name: "Essai" }),
    });
    return { statut: r.status, presence: (await fetch("/api/presence/synthese")).status };
  });
  expect(refus).toEqual({ statut: 403, presence: 403 });

  // Export téléchargeable (D30)
  await page.goto("/exports");
  const telechargement = page.waitForEvent("download");
  await page.getByRole("link", { name: "Excel" }).first().click();
  expect((await telechargement).suggestedFilename()).toMatch(/^mon-airbnb-mensuel-.*\.xlsx$/);
});
