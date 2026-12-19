import { useEffect, useRef, useState } from "react";
import { claimUi, confirmClaim, getMeta, understand } from "./api.js";
import { ErrorCard } from "./components/ErrorCard.jsx";
import { Render } from "./Render.jsx";

const API_LABEL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const DEFAULT_CAP_PER_HEAD = "400";
const MAX_IMAGE_DIM = 1600;

function friendlyError(err) {
  const msg = err?.message || "";
  if (err instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(msg)) {
    return `Could not reach the backend at ${API_LABEL}. Make sure the server is running and try again.`;
  }
  return msg || "Something went wrong. Please try again.";
}

async function downscaleImage(file) {
  if (!file.type.startsWith("image/")) return file;
  try {
    const bitmap = await createImageBitmap(file);
    const largest = Math.max(bitmap.width, bitmap.height);
    if (largest <= MAX_IMAGE_DIM) {
      bitmap.close();
      return file;
    }
    const scale = MAX_IMAGE_DIM / largest;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      bitmap.close();
      return file;
    }
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
    if (!blob) return file;
    return new File([blob], file.name.replace(/\.[^.]+$/, ".jpg"), { type: "image/jpeg" });
  } catch {
    return file;
  }
}

export function App() {
  const isDevPreview = new URLSearchParams(window.location.search).get("dev") === "1";

  const [phase, setPhase] = useState("idle"); // idle | working | resolve | done
  const [demoMode, setDemoMode] = useState(false);
  const [error, setError] = useState("");

  const [files, setFiles] = useState([]);
  const [previews, setPreviews] = useState([]); // [{ name, url }]
  const [transcript, setTranscript] = useState("");
  const [listening, setListening] = useState(false);
  const [speechNotice, setSpeechNotice] = useState("");

  const [claim, setClaim] = useState(null);
  const [cards, setCards] = useState([]);
  const [selectedActions, setSelectedActions] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [savedId, setSavedId] = useState("");

  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);
  const previewsRef = useRef([]);

  useEffect(() => {
    previewsRef.current = previews;
  }, [previews]);

  useEffect(() => {
    return () => {
      for (const p of previewsRef.current) {
        URL.revokeObjectURL(p.url);
      }
      recognitionRef.current?.stop?.();
    };
  }, []);

  useEffect(() => {
    getMeta()
      .then((data) => setDemoMode(Boolean(data.demo)))
      .catch((err) => {
        if (!isDevPreview) setError(friendlyError(err));
      });
  }, [isDevPreview]);

  useEffect(() => {
    if (!isDevPreview) return;
    fetch("/sample-cards.json")
      .then((res) => {
        if (!res.ok) throw new Error(`Could not load sample-cards.json (${res.status})`);
        return res.json();
      })
      .then((data) => setCards(Array.isArray(data.cards) ? data.cards : []))
      .catch((err) => setError(friendlyError(err)));
  }, [isDevPreview]);

  function revokeAllPreviews(list) {
    for (const p of list) {
      URL.revokeObjectURL(p.url);
    }
  }

  function handleFileChange(event) {
    const picked = Array.from(event.target.files || []);
    if (picked.length === 0) return;
    revokeAllPreviews(previews);
    setFiles(picked);
    setPreviews(picked.map((f) => ({ name: f.name, url: URL.createObjectURL(f) })));
    setError("");
  }

  function handleMicToggle() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setSpeechNotice("Voice input is not supported in this browser. Type your sentence below.");
      return;
    }
    if (listening) {
      recognitionRef.current?.stop?.();
      setListening(false);
      return;
    }
    try {
      const rec = new SpeechRec();
      rec.lang = "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event) => {
        const spoken = event.results?.[0]?.[0]?.transcript || "";
        if (spoken) {
          setTranscript((prev) => (prev.trim() ? `${prev.trim()} ${spoken}` : spoken));
        }
        setSpeechNotice("");
      };
      rec.onerror = (event) => {
        setSpeechNotice(`Voice error (${event.error || "unknown"}). You can type below instead.`);
        setListening(false);
      };
      rec.onend = () => setListening(false);
      recognitionRef.current = rec;
      setSpeechNotice("Listening… speak your expense sentence.");
      setListening(true);
      rec.start();
    } catch {
      setSpeechNotice("Could not start the microphone. You can type below instead.");
      setListening(false);
    }
  }

  function handleAction(field, action) {
    setSelectedActions((prev) => ({ ...prev, [field]: action }));
  }

  async function handleGo() {
    setError("");
    if (files.length === 0) {
      setError("Add at least one receipt photo before continuing.");
      return;
    }
    setPhase("working");
    try {
      const scaledFiles = await Promise.all(files.map(downscaleImage));
      const understood = await understand(scaledFiles, transcript.trim());
      const uiResponse = await claimUi({
        receipts: understood.receipts,
        people: understood.people,
        payer: understood.payer,
        cap_per_head: DEFAULT_CAP_PER_HEAD,
      });

      const serverCards = Array.isArray(uiResponse.cards) ? uiResponse.cards : [];
      const firstPreview = previews[0]?.url;
      const nextCards = firstPreview
        ? [{ component: "receipt_view", props: { image: firstPreview } }, ...serverCards]
        : serverCards;

      setClaim(uiResponse.claim);
      setCards(nextCards);
      setSelectedActions(uiResponse.claim?.excess && Number(uiResponse.claim.excess) > 0 ? { meals_cap: "split" } : {});
      setPhase("resolve");
    } catch (err) {
      setError(friendlyError(err));
      setPhase("idle");
    }
  }

  async function handleConfirmSubmit() {
    if (!claim) return;
    setError("");
    setSubmitting(true);
    try {
      const handling = selectedActions.meals_cap || "split";
      const res = await confirmClaim({ claim, excess_handling: handling });
      setSavedId(res.id || "saved");
      setPhase("done");
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setSubmitting(false);
    }
  }

  function handleStartOver() {
    recognitionRef.current?.stop?.();
    revokeAllPreviews(previews);
    setFiles([]);
    setPreviews([]);
    setTranscript("");
    setListening(false);
    setSpeechNotice("");
    setClaim(null);
    setCards([]);
    setSelectedActions({});
    setSavedId("");
    setError("");
    setPhase("idle");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  return (
    <main className="app">
      <header className="header">
        <h1 className="brand">
          Hisaab<span className="brand-dot">.</span>
        </h1>
        {demoMode && <span className="badge">Demo mode</span>}
      </header>

      <div className="stack">
        {error && <ErrorCard message={error} />}

        {isDevPreview ? (
          <Render cards={cards} onAction={handleAction} selectedActions={selectedActions} />
        ) : (
          <>
            {phase === "idle" && (
              <>
                <section className="card">
                  <p className="card-label">1. Receipt photos</p>
                  <input
                    ref={fileInputRef}
                    className="file-input-hidden"
                    type="file"
                    accept="image/*"
                    multiple
                    capture="environment"
                    onChange={handleFileChange}
                  />
                  <div className="upload-row">
                    <button
                      type="button"
                      className="btn"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      Add receipts
                    </button>
                    {files.length > 0 && (
                      <span className="muted">
                        {files.length} {files.length === 1 ? "photo" : "photos"} selected
                      </span>
                    )}
                  </div>
                  {previews.length > 0 && (
                    <div className="thumb-grid">
                      {previews.map((p, idx) => (
                        <div key={`${p.name}-${idx}`} className="thumb">
                          <img src={p.url} alt={`Receipt ${idx + 1}: ${p.name}`} />
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                <section className="card">
                  <p className="card-label">2. Say or type what happened</p>
                  <textarea
                    className="transcript-box"
                    placeholder="Example: Claim the fest dinner, split it with Sayan and Rishan, put the auto fare under travel"
                    value={transcript}
                    onChange={(e) => setTranscript(e.target.value)}
                  />
                  <div className="actions" style={{ marginTop: 12 }}>
                    <button
                      type="button"
                      className={`btn ${listening ? "mic-btn-active" : ""}`}
                      onClick={handleMicToggle}
                    >
                      {listening ? "Stop listening" : "Use mic"}
                    </button>
                  </div>
                  {speechNotice && <p className="notice-text">{speechNotice}</p>}
                </section>

                <button type="button" className="btn btn-primary go-btn" onClick={handleGo}>
                  Go
                </button>
              </>
            )}

            {phase === "working" && (
              <section className="card" role="status">
                <p className="card-label">Working</p>
                <p className="card-message" style={{ marginBottom: 0 }}>
                  <span className="spinner" aria-hidden="true" />
                  Reading receipts and checking the math…
                </p>
              </section>
            )}

            {phase === "resolve" && (
              <>
                <Render
                  cards={cards}
                  onAction={handleAction}
                  selectedActions={selectedActions}
                />
                <div className="actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={submitting}
                    onClick={handleConfirmSubmit}
                  >
                    {submitting ? "Submitting…" : "Confirm and submit"}
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={submitting}
                    onClick={handleStartOver}
                  >
                    Start over
                  </button>
                </div>
              </>
            )}

            {phase === "done" && (
              <section className="card card-success" role="status">
                <p className="card-label">Claim saved</p>
                <p className="card-message">
                  Saved as <span className="success-id">{savedId}</span> (excess handling:{" "}
                  {selectedActions.meals_cap || "split"}).
                </p>
                <button type="button" className="btn btn-primary" onClick={handleStartOver}>
                  Start over
                </button>
              </section>
            )}
          </>
        )}
      </div>
    </main>
  );
}
