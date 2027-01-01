import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { BoutonAjout } from "./Navigation";

describe("Menu « + »", () => {
  it("s'ouvre sur le premier choix, se parcourt aux flèches et se ferme avec Échap", async () => {
    const utilisateur = userEvent.setup();
    render(<MemoryRouter><BoutonAjout /></MemoryRouter>);
    await utilisateur.click(screen.getByRole("button", { name: "Ajouter" }));
    const liens = screen.getAllByRole("link");
    expect(liens[0]).toHaveFocus();
    await utilisateur.keyboard("{ArrowDown}");
    expect(liens[1]).toHaveFocus();
    await utilisateur.keyboard("{ArrowUp}{ArrowUp}");
    expect(liens[liens.length - 1]).toHaveFocus(); // retour à la fin : le parcours boucle
    await utilisateur.keyboard("{Escape}");
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByRole("button", { name: "Ajouter" })).toHaveFocus();
  });
});
