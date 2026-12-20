import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("affiche la marque et indique que le serveur répond", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 200 })));
    render(<App />);
    expect(screen.getByRole("img", { name: "HGMubarak" })).toBeInTheDocument();
    expect(await screen.findByText("Serveur joignable")).toBeInTheDocument();
  });

  it("signale clairement un serveur injoignable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("réseau")));
    render(<App />);
    expect(await screen.findByText(/Serveur injoignable/)).toBeInTheDocument();
  });
});
