import "@testing-library/jest-dom/vitest";
import { beforeEach } from "vitest";

// Les tests existants comparent les montants en FCFA seuls : l'équivalent en euros est masqué par défaut ici,
// et vérifié par des tests dédiés (Euros.test.tsx).
beforeEach(() => window.localStorage.setItem("monairbnb.euros", "non"));
