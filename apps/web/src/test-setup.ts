import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// Remise à zéro complète après chaque test : un test qui échoue ne pollue pas les suivants.
afterEach(() => {
  vi.useRealTimers();
  try {
    cleanup();
  } finally {
    document.body.innerHTML = "";
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  }
});
