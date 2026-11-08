import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, vi } from "vitest";

import Depenses from "./Depenses";

afterEach(() => vi.unstubAllGlobals());

const depense = (id: number) => ({
  id, category_id: 1, supplier_id: null, label: `Achat ${id}`, expense_date: "2026-03-01", payment_date: null,
  service_period_start: null, service_period_end: null, invoice_number: null, amount_excl_tax: null, tax_amount: null,
  amount_total: "1000.00", currency: "XOF", is_credit_note: false, payment_method: null, status: "paye",
  reservation_id: null, statement_id: null, owner_approved: true, cancel_reason: null, comments: null,
  origin: "saisie", documents: [], version: 1,
});

test("liste paginée : totaux sur l'ensemble, « Afficher plus » charge la page suivante", async () => {
  const urls: string[] = [];
  vi.stubGlobal("fetch", vi.fn((url: string) => {
    urls.push(url);
    const corps = url.startsWith("/api/categories") ? []
      : url.includes("decalage=100")
        ? { depenses: [depense(101)], total_par_devise: { XOF: "101000.00" }, nombre: 101 }
        : { depenses: Array.from({ length: 100 }, (_, i) => depense(i + 1)), total_par_devise: { XOF: "101000.00" }, nombre: 101 };
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(corps) });
  }));

  render(<MemoryRouter><Depenses /></MemoryRouter>);
  expect(await screen.findByText(/101 dépense\(s\)/)).toBeInTheDocument();
  expect(screen.getAllByRole("link", { name: /Achat/ })).toHaveLength(100);
  await userEvent.click(screen.getByRole("button", { name: "Afficher plus (100 sur 101)" }));
  expect(await screen.findByRole("link", { name: /Achat 101/ })).toBeInTheDocument();
  expect(screen.getAllByRole("link", { name: /Achat/ })).toHaveLength(101);
  expect(screen.queryByRole("button", { name: /Afficher plus/ })).toBeNull();
  expect(urls.some((u) => u.includes("limite=100&decalage=100"))).toBe(true);
});
