import { useEffect, useState } from "react";
import { Logo } from "./components/Logo";
import "./App.css";

type ApiState = "attente" | "ok" | "injoignable";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8010";

export function App() {
  const [api, setApi] = useState<ApiState>("attente");

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API_URL}/health`, { signal: controller.signal })
      .then((response) => setApi(response.ok ? "ok" : "injoignable"))
      .catch((error: unknown) => {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setApi("injoignable");
        }
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="socle">
      <header className="socle__marque">
        <Logo size={44} />
        <p className="socle__nom">
          <strong>HG</strong>Mubarak
        </p>
      </header>
      <h1>Le socle est en place</h1>
      <p>Les écrans arriveront module par module, après validation des maquettes.</p>
      <output className={`socle__etat socle__etat--${api}`}>
        {api === "attente" && "Connexion au serveur…"}
        {api === "ok" && "Serveur joignable"}
        {api === "injoignable" && "Serveur injoignable : lancez l'API"}
      </output>
    </main>
  );
}
