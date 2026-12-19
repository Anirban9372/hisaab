import { useEffect, useState } from "react";
import { getMeta } from "./api.js";
import { ErrorCard } from "./components/ErrorCard.jsx";
import { Render } from "./Render.jsx";

export function App() {
  const isDevPreview = new URLSearchParams(window.location.search).get("dev") === "1";
  const [cards, setCards] = useState([]);
  const [error, setError] = useState("");
  const [demoMode, setDemoMode] = useState(false);
  const [selectedActions, setSelectedActions] = useState({});

  useEffect(() => {
    getMeta()
      .then((data) => setDemoMode(Boolean(data.demo)))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!isDevPreview) return;
    fetch("/sample-cards.json")
      .then((res) => {
        if (!res.ok) throw new Error(`Could not load sample-cards.json (${res.status})`);
        return res.json();
      })
      .then((data) => setCards(Array.isArray(data.cards) ? data.cards : []))
      .catch((err) => setError(err.message));
  }, [isDevPreview]);

  function handleAction(field, action) {
    setSelectedActions((prev) => ({ ...prev, [field]: action }));
  }

  return (
    <main className="app">
      <header className="header">
        <h1 className="brand">
          Hisaab<span className="brand-dot">.</span>
        </h1>
        {demoMode && <span className="badge">Demo mode</span>}
      </header>

      {error && <ErrorCard message={error} />}

      {isDevPreview ? (
        <Render cards={cards} onAction={handleAction} selectedActions={selectedActions} />
      ) : (
        <section className="card">
          <p className="card-label">Renderer ready</p>
          <p className="card-message" style={{ marginBottom: 0 }}>
            Open <code>?dev=1</code> to preview sample cards. Capture screen arrives in Phase 4.
          </p>
        </section>
      )}
    </main>
  );
}
