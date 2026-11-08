// Parcours complets sur iPhone (WebKit), contre la vraie API et une base contenant l'historique anonymisé.
import { readFileSync } from "node:fs";
import { expect, type Page, test } from "@playwright/test";

const MOT_DE_PASSE = process.env.E2E_MOT_DE_PASSE ?? "";
const CSV_AIRBNB = "../backend/tests/data/airbnb_reservations_anonymise.csv";
// Plus petite image PNG valide (1 × 1 pixel), en guise de photo de facture
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);

async function seConnecter(page: Page) {
  await page.goto("/");
  await page.getByLabel("Identifiant").fill("proprietaire");
  await page.getByLabel("Mot de passe").fill(MOT_DE_PASSE);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByRole("navigation", { name: "Navigation principale" })).toBeVisible();
}

/** Aucun défilement horizontal : la page tient dans la largeur de l'iPhone. */
async function tientDansLaLargeur(page: Page) {
  const debord = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(debord, `débordement horizontal sur ${page.url()}`).toBeLessThanOrEqual(0);
}

test.beforeEach(async ({ page }) => {
  await seConnecter(page);
});

test("aujourd'hui et tableau de bord : actions, chiffres de l'historique", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Aujourd'hui" })).toBeVisible();
  await expect(page.getByRole("region", { name: "À traiter" })).toBeVisible();
  await expect(page.getByText(/3\s221\s158\sFCFA/).first()).toBeVisible(); // parts annoncées et non versées
  await tientDansLaLargeur(page);
  await page.getByRole("link", { name: /Revenus, dépenses et résultat par mois/ }).click();
  await expect(page.getByText(/4\s679\s389\sFCFA/).first()).toBeVisible(); // revenu net déclaré
  await tientDansLaLargeur(page);
});

test("saisie d'une dépense puis ajout de sa facture", async ({ page }) => {
  // Par le bouton « + », depuis n'importe quel écran
  await page.getByRole("button", { name: "Ajouter" }).click();
  await page.getByRole("link", { name: "Nouvelle dépense" }).click();
  const formulaire = page.locator("form").filter({ has: page.getByRole("button", { name: "Enregistrer la dépense" }) });
  // Saisie rapide : montant, libellé, catégorie, date ; les autres champs restent repliés
  await formulaire.getByLabel("Montant", { exact: true }).fill("4500");
  await expect(formulaire.getByLabel("Montant", { exact: true })).toHaveValue("4 500");
  await formulaire.getByLabel("Libellé").fill("Ampoules salon (essai e2e)");
  await formulaire.getByLabel("Autre catégorie").selectOption({ label: "Maintenance et réparations" });
  await formulaire.getByLabel("Date", { exact: true }).fill("2026-10-20");
  await tientDansLaLargeur(page);
  await formulaire.getByRole("button", { name: "Enregistrer la dépense" }).click();
  await expect(page.getByText("Dépense enregistrée")).toBeVisible();
  const ligne = page.getByRole("link", { name: /Ampoules salon \(essai e2e\)/ });
  await expect(ligne).toBeVisible();
  await tientDansLaLargeur(page);
  await ligne.click();
  await expect(page.getByText("Aucun justificatif.")).toBeVisible();
  await page.locator('input[type="file"]').setInputFiles({ name: "facture-ampoules.png", mimeType: "image/png", buffer: PNG });
  await expect(page.getByRole("link", { name: "facture-ampoules.png" })).toBeVisible();
  await expect(page.getByText("Aucun justificatif.")).toHaveCount(0);
});

test("import Airbnb : aperçu, confirmation, réimport sans doublon", async ({ page }) => {
  await page.goto("/imports");
  const fichier = { name: "reservations.csv", mimeType: "text/csv", buffer: readFileSync(CSV_AIRBNB) };
  await page.locator('input[type="file"]').setInputFiles(fichier);
  const apercu = page.getByRole("region", { name: "Aperçu de l'import" });
  await expect(apercu.getByRole("heading", { name: /rien n'est encore enregistré/ })).toBeVisible();
  await tientDansLaLargeur(page);
  await apercu.getByRole("button", { name: "Confirmer l'import" }).click();
  await expect(apercu).toHaveCount(0);
  await page.locator('input[type="file"]').setInputFiles(fichier);
  await expect(apercu.getByText(/déjà importée/i).first()).toBeVisible();
  await apercu.getByRole("button", { name: "Abandonner" }).click();
});

test("rapport mensuel PDF et export Excel téléchargés", async ({ page }) => {
  await page.goto("/rapport");
  await page.getByLabel("Mois du rapport").fill("2026-01");
  const [pdf] = await Promise.all([page.waitForEvent("download"),
    page.getByRole("link", { name: "Télécharger le PDF" }).click()]);
  expect(pdf.suggestedFilename()).toMatch(/\.pdf$/);
  await tientDansLaLargeur(page);
  await page.goto("/exports");
  const [xlsx] = await Promise.all([page.waitForEvent("download"),
    page.getByRole("listitem").filter({ hasText: "Historique mensuel" }).getByRole("link", { name: "Excel" }).click()]);
  expect(xlsx.suggestedFilename()).toMatch(/^mon-airbnb-mensuel-.*\.xlsx$/);
  await tientDansLaLargeur(page);
});

test("écrans de contrôle lisibles sur iPhone", async ({ page }) => {
  for (const chemin of ["/", "/argent", "/controle", "/anomalies", "/comptes-rendus", "/reservations", "/internet", "/sante", "/regularisation",
    "/contrat", "/parametres", "/acces"]) {
    await page.goto(chemin);
    await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
    await tientDansLaLargeur(page);
  }
});

test("présence : dépôt d'une capture, jours cochés, période affichée", async ({ page }) => {
  await page.goto("/presence");
  await page.getByLabel("Mois").fill("2026-10");
  await page.getByLabel("Capture faite le").fill("2026-10-23");
  await page.locator('input[type="file"]').setInputFiles({ name: "tapo-octobre.png", mimeType: "image/png", buffer: PNG });
  const saisie = page.getByRole("region", { name: "Saisie de la capture" });
  await expect(saisie.getByRole("button", { name: "Valider" })).toBeVisible();
  await tientDansLaLargeur(page);
  for (const jour of ["17", "18", "19", "20", "21"]) await saisie.getByRole("button", { name: `${jour}/10/2026`, exact: true }).click();
  await saisie.getByRole("button", { name: "Valider" }).click();
  const periodes = page.getByRole("region", { name: "Périodes de présence" });
  await expect(periodes).toContainText("17/10/2026 → 21/10/2026 · 5 jour(s)");
  await expect(periodes).toContainText("sans séjour déclaré");
  await expect(page.getByLabel("10/10/2026 : aucune détection")).toBeVisible();
  await tientDansLaLargeur(page);
});
