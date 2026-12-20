import { useEffect, useRef, useState } from "react";
import { claimUi, confirmClaim, getMeta, understand } from "./api.js";
import { ErrorCard } from "./components/ErrorCard.jsx";
import { Render } from "./Render.jsx";

const API_LABEL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const DEFAULT_CAP_PER_HEAD = "400";
const MAX_IMAGE_DIM = 1600;
const DEMO_SENTENCE =
  "Claim the fest dinner, split it with Sayan and Rishan, put the auto fare under travel";

const SOURCE_LABELS = {
  live: "Live scan",
  cache: "Cached scan",
  demo: "Demo fixtures",
};

function nowTime() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function friendlyError(err) {
  const msg = err?.message || "";
  if (err instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(msg)) {
    return `Could not reach the backend at ${API_LABEL}. Make sure the server is running and try again.`;
  }
  return msg || "Something went wrong. Please try again.";
}

function formatSplitSummary(transfers) {
  if (!transfers.length) return "Excess split: no transfers needed";
  const allSame =
    transfers.length > 1 &&
    transfers.every(
      (t) => t.amount === transfers[0].amount && t.to_person === transfers[0].to_person
    );
  if (allSame) {
    const names = transfers.map((t) => t.from_person);
    const joined = names.length === 2 ? `${names[0]} and ${names[1]}` : names.join(", ");
    return `Excess split: ${joined} owe Rs ${transfers[0].amount} each`;
  }
  const parts = transfers.map((t) => `${t.from_person} owes ${t.to_person} Rs ${t.amount}`);
  return `Excess split: ${parts.join(", ")}`;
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

function initialMessages() {
  return [
    {
      id: "welcome",
      role: "assistant",
      text: "Attach receipt photos and tell me what to claim, or tap Try demo.",
      time: nowTime(),
    },
  ];
}

export function App() {
  const isDevPreview = new URLSearchParams(window.location.search).get("dev") === "1";

  const [phase, setPhase] = useState("idle"); // idle | working | resolve | done
  const [hasStarted, setHasStarted] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [progress, setProgress] = useState({ understand: "pending", claimUi: "pending" });
  const [demoMode, setDemoMode] = useState(false);
  const [error, setError] = useState("");

  const [messages, setMessages] = useState(initialMessages);
  const [files, setFiles] = useState([]);
  const [previews, setPreviews] = useState([]); // [{ name, url }]
  const [transcript, setTranscript] = useState("");
  const [listening, setListening] = useState(false);
  const [speechNotice, setSpeechNotice] = useState("");

  const [claim, setClaim] = useState(null);
  const [cards, setCards] = useState([]);
  const [scanSource, setScanSource] = useState("");
  const [selectedActions, setSelectedActions] = useState({});
  const [decisionMade, setDecisionMade] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [savedId, setSavedId] = useState("");

  const fileInputRef = useRef(null);
  const recognitionRef = useRef(null);
  const previewsRef = useRef([]);
  const messagesEndRef = useRef(null);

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
    messagesEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages]);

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

  function addMessage(role, text, checklist = null) {
    setMessages((prev) => [
      ...prev,
      {
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        role,
        text,
        checklist,
        time: nowTime(),
      },
    ]);
  }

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
    setHasStarted(true);
    addMessage(
      "user",
      `Attached ${picked.length} ${picked.length === 1 ? "receipt" : "receipts"} (${picked
        .map((f) => f.name)
        .join(", ")}).`
    );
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
    setDecisionMade(true);
  }

  async function runFlow(filesToSend, sentence, allowZeroImages = false) {
    setHasStarted(true);
    setError("");
    const text = sentence.trim();
    if (filesToSend.length === 0 && !allowZeroImages) {
      addMessage("assistant", "Attach at least one receipt photo first, or use Demo mode.");
      setError("Add at least one receipt photo before continuing.");
      return;
    }

    addMessage("user", text || "Process attached receipts");
    setTranscript("");
    setPhase("working");
    setProgress({ understand: "active", claimUi: "pending" });

    try {
      const scaledFiles = await Promise.all(filesToSend.map(downscaleImage));
      const understood = await understand(scaledFiles, text);
      setProgress({ understand: "done", claimUi: "active" });

      const uiResponse = await claimUi({
        receipts: understood.receipts,
        people: understood.people,
        payer: understood.payer,
        cap_per_head: DEFAULT_CAP_PER_HEAD,
      });
      setProgress({ understand: "done", claimUi: "done" });

      const serverCards = Array.isArray(uiResponse.cards) ? uiResponse.cards : [];
      const firstPreview = previews[0]?.url;
      const nextCards = firstPreview
        ? [{ component: "receipt_view", props: { image: firstPreview } }, ...serverCards]
        : serverCards;

      const nextClaim = uiResponse.claim;
      const source = understood.source || "";
      const receiptCount = Array.isArray(understood.receipts) ? understood.receipts.length : 0;
      const warnings = Array.isArray(nextClaim?.gate_failures)
        ? nextClaim.gate_failures.length
        : 0;
      const checklist = [
        `Read ${receiptCount} ${receiptCount === 1 ? "receipt" : "receipts"}${
          SOURCE_LABELS[source] ? ` (${SOURCE_LABELS[source]})` : ""
        }`,
        warnings > 0 ? `${warnings} ${warnings === 1 ? "warning" : "warnings"}` : "Totals match",
      ];
      if (nextClaim?.excess && Number(nextClaim.excess) > 0) {
        checklist.push(`Meals Rs ${nextClaim.excess} over cap`);
      }

      setClaim(nextClaim);
      setCards(nextCards);
      setScanSource(source);
      const hasExcess = Boolean(nextClaim?.excess && Number(nextClaim.excess) > 0);
      setSelectedActions(hasExcess ? { meals_cap: "split" } : {});
      setDecisionMade(!hasExcess);
      setPhase("resolve");
      addMessage("assistant", "Prepared your claim in the workspace.", checklist);
    } catch (err) {
      const msg = friendlyError(err);
      setError(msg);
      setProgress({ understand: "pending", claimUi: "pending" });
      setPhase("idle");
      addMessage("assistant", msg);
    }
  }

  function handleSend() {
    if (phase === "working") return;
    runFlow(files, transcript, demoMode);
  }

  function handleTextareaKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      handleSend();
    }
  }

  function handleTryDemo() {
    if (phase === "working") return;
    if (!demoMode && files.length === 0) {
      addMessage(
        "assistant",
        "Demo mode is off on the backend. Attach a receipt photo or start the backend with DEMO_MODE=1."
      );
      return;
    }
    runFlow(files, DEMO_SENTENCE, demoMode);
  }

  function handleDrop(event) {
    event.preventDefault();
    setIsDragging(false);
    const dropped = Array.from(event.dataTransfer?.files || []).filter((file) =>
      ["image/jpeg", "image/png", "image/webp"].includes(file.type)
    );
    if (!dropped.length) return;
    revokeAllPreviews(previews);
    setFiles(dropped);
    setPreviews(dropped.map((file) => ({ name: file.name, url: URL.createObjectURL(file) })));
    setHasStarted(true);
    setError("");
    addMessage("user", `Attached ${dropped.length} ${dropped.length === 1 ? "receipt" : "receipts"}.`);
  }

  function handleWhoOwesWhom() {
    if (!claim) {
      addMessage("assistant", "No claim yet. Add receipts or tap Try demo first.");
      return;
    }
    if (selectedActions.meals_cap === "claim_all") {
      addMessage(
        "assistant",
        `Full amount claimed. Excess Rs ${claim.excess} is flagged for approver review, so there are no split transfers.`
      );
      return;
    }
    const list = Array.isArray(claim.transfers) ? claim.transfers : [];
    if (list.length === 0) {
      addMessage("assistant", "No one owes anyone — there are no transfers.");
      return;
    }
    const lines = list.map((t) => `${t.from_person} owes ${t.to_person} Rs ${t.amount}`);
    addMessage("assistant", lines.join("\n"));
  }

  function handleWhatIsOverCap() {
    if (!claim) {
      addMessage("assistant", "No claim yet. Add receipts or tap Try demo first.");
      return;
    }
    if (!claim.excess || Number(claim.excess) <= 0) {
      addMessage("assistant", "Meals are within the cap (Rs 0.00 excess).");
      return;
    }
    addMessage("assistant", `Meals are Rs ${claim.excess} over the cap.`);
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
      addMessage("assistant", `Claim submitted and saved as ${res.id || "saved"}.`);
    } catch (err) {
      const msg = friendlyError(err);
      setError(msg);
      addMessage("assistant", msg);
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
    setScanSource("");
    setSelectedActions({});
    setDecisionMade(false);
    setSavedId("");
    setError("");
    setProgress({ understand: "pending", claimUi: "pending" });
    setPhase("idle");
    addMessage("assistant", "Ready for a new claim. Attach receipts or tap Try demo.");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  const transfers = Array.isArray(claim?.transfers) ? claim.transfers : [];
  const isClaimAll = selectedActions.meals_cap === "claim_all";
  const visibleCards = isClaimAll
    ? cards.filter((c) => c.component !== "settlement_list")
    : cards;
  const doneHandlingText = isClaimAll
    ? "Excess flagged for approver review"
    : formatSplitSummary(transfers);

  let statusLabel = "Awaiting receipts";
  let statusClass = "status-pill";
  if (phase === "resolve") {
    const hasConfirm = cards.some((c) => c.component === "confirm_card");
    if (hasConfirm && !decisionMade) {
      statusLabel = "Needs your decision";
      statusClass = "status-pill decision";
    } else {
      statusLabel = "Ready to submit";
      statusClass = "status-pill ready";
    }
  } else if (phase === "done") {
    statusLabel = "Submitted";
    statusClass = "status-pill submitted";
  }

  if (isDevPreview) {
    return (
      <main className="app app-dev">
        <header className="header">
          <h1 className="brand">
            Hisaab<span className="brand-dot">.</span>
          </h1>
          {demoMode && (
            <span className="badge" aria-label="Running in demo mode">
              Demo mode
            </span>
          )}
        </header>
        <div className="stack">
          {error && <ErrorCard message={error} />}
          <Render cards={cards} onAction={handleAction} selectedActions={selectedActions} />
        </div>
      </main>
    );
  }

  return (
    <main className={`app ${!hasStarted && phase === "idle" ? "app-landing" : ""}`}>
      <header className="header">
        <h1 className="brand">
          Hisaab<span className="brand-dot">.</span>
        </h1>
        {demoMode && (
          <span className="badge" aria-label="Running in demo mode">
            Demo mode
          </span>
        )}
      </header>

      {!hasStarted && phase === "idle" ? (
        <section className="landing" aria-labelledby="landing-title">
          <div className="hero-copy">
            <p className="eyebrow">Expense claims, without the dashboard</p>
            <h2 id="landing-title">Show it. Say it. <span>Settled.</span></h2>
            <p className="hero-subline">Turn receipt photos and one sentence into a checked expense claim and a clear settlement.</p>
          </div>
          <div className="landing-actions">
            <article
              className={`landing-card upload-card ${isDragging ? "is-dragging" : ""}`}
              onDragEnter={(event) => { event.preventDefault(); setIsDragging(true); }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setIsDragging(false); }}
              onDrop={handleDrop}
            >
              <input ref={fileInputRef} className="file-input-hidden" type="file" accept="image/jpeg,image/png,image/webp" multiple capture="environment" aria-label="Upload receipt photos" onChange={handleFileChange} />
              <span className="landing-icon" aria-hidden="true">↥</span>
              <p className="card-label">Start with a receipt</p>
              <h3>Add receipts</h3>
              <p className="muted">Drop a photo here, or choose one from your device.</p>
              <button type="button" className="btn btn-primary" onClick={() => fileInputRef.current?.click()}>Choose receipts</button>
              <label className="landing-sentence-label" htmlFor="landing-sentence">Or describe the claim</label>
              <textarea id="landing-sentence" className="composer-textarea" placeholder="Dinner with Sayan and Rishan…" value={transcript} onChange={(event) => setTranscript(event.target.value)} />
              <button type="button" className="landing-text-submit" disabled={!transcript.trim()} onClick={handleSend}>Continue with sentence <span aria-hidden="true">→</span></button>
            </article>
            <article className="landing-card demo-card">
              <span className="demo-label">Demo fixtures</span>
              <span className="landing-icon demo-icon" aria-hidden="true">✦</span>
              <p className="card-label">See the flow</p>
              <h3>Try demo</h3>
              <p className="muted">Explore synthetic dinner and travel receipts, a cap decision, and settlement.</p>
              <button type="button" className="btn btn-secondary" onClick={handleTryDemo}>Load demo <span aria-hidden="true">→</span></button>
            </article>
          </div>
          <div className="landing-principles">
            <article><span>01</span><h3>Scan or say it</h3><p>Attach receipts and describe the claim in your own words.</p></article>
            <article><span>02</span><h3>The gate checks the total</h3><p>Receipt items and taxes are checked against the printed total.</p></article>
            <article><span>03</span><h3>Cap, split and settle</h3><p>Python applies the meals cap and calculates who owes whom.</p></article>
          </div>
          {error && <ErrorCard message={error} />}
        </section>
      ) : (
      <div className="workspace-grid">
        <section className="pane chat-pane" aria-label="Chat">
          <div className="chat-messages" aria-live="polite">
            {messages.map((m) => (
              <article
                key={m.id}
                className={`bubble ${m.role === "user" ? "bubble-user" : "bubble-assistant"}`}
              >
                <p className="bubble-text">{m.text}</p>
                {Array.isArray(m.checklist) && m.checklist.length > 0 && (
                  <ul className="bubble-checklist">
                    {m.checklist.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                )}
                <p className="bubble-time">{m.time}</p>
              </article>
            ))}
            <div ref={messagesEndRef} />
          </div>

          <div className="chip-row" aria-label="Quick actions">
            <button type="button" className="chip" onClick={handleTryDemo}>
              Try demo
            </button>
            <button
              type="button"
              className="chip"
              onClick={() => fileInputRef.current?.click()}
            >
              Add receipts
            </button>
            <button type="button" className="chip" onClick={handleWhoOwesWhom}>
              Who owes whom?
            </button>
            <button type="button" className="chip" onClick={handleWhatIsOverCap}>
              What is over the cap?
            </button>
          </div>

          <div className="chat-composer">
            <input
              ref={fileInputRef}
              className="file-input-hidden"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              capture="environment"
              aria-label="Upload receipt photos"
              onChange={handleFileChange}
            />

            {previews.length > 0 && (
              <div className="thumb-grid" style={{ marginTop: 0 }}>
                {previews.map((p, idx) => (
                  <div key={`${p.name}-${idx}`} className="thumb">
                    <img src={p.url} alt={`Receipt ${idx + 1}: ${p.name}`} />
                  </div>
                ))}
              </div>
            )}

            <div className="composer-input-row">
              <textarea
                className="composer-textarea"
                aria-label="Describe the expense and who splits it"
                placeholder="Type or use mic (Enter to send)…"
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                onKeyDown={handleTextareaKeyDown}
              />
            </div>

            <div className="composer-controls">
              <button
                type="button"
                className="btn btn-compact"
                aria-label="Attach receipt photos"
                onClick={() => fileInputRef.current?.click()}
              >
                Attach
              </button>
              <button
                type="button"
                className={`btn btn-compact ${listening ? "mic-btn-active" : ""}`}
                aria-label={listening ? "Stop voice recording" : "Start voice recording"}
                aria-pressed={listening}
                onClick={handleMicToggle}
              >
                {listening ? "Stop mic" : "Mic"}
              </button>
              <button
                type="button"
                className="btn btn-primary btn-compact"
                style={{ marginLeft: "auto" }}
                disabled={phase === "working"}
                aria-label="Send message and analyze receipts"
                onClick={handleSend}
              >
                Send
              </button>
            </div>
            {speechNotice && (
              <p className="notice-text" role="status" style={{ marginTop: 0 }}>
                {speechNotice}
              </p>
            )}
          </div>
        </section>

        <section className="pane workspace-pane" aria-label="Workspace">
          <div className="workspace-strip">
            <div className="workspace-strip-left">
              <span className={statusClass}>{statusLabel}</span>
              {claim?.reimbursable && (
                <span className="strip-total">Reimbursable Rs {claim.reimbursable}</span>
              )}
            </div>
            <div className="workspace-strip-right">
              {SOURCE_LABELS[scanSource] && (
                <span className="badge badge-source">{SOURCE_LABELS[scanSource]}</span>
              )}
            </div>
          </div>

          {error && <ErrorCard message={error} />}

          {phase === "idle" && (
            <section className="card">
              <p className="card-label">Workspace</p>
              <p className="card-message" style={{ marginBottom: 0 }}>
                Attach receipt photos and send a sentence in the chat, or tap{" "}
                <strong>Try demo</strong> to see a full claim and settlement.
              </p>
            </section>
          )}

          {phase === "working" && (
            <section className="card" role="status" aria-live="polite">
              <p className="card-label">Working</p>
              <ol className="progress-list">
                <li className={`progress-step ${progress.understand}`}>
                  <span className="step-dot" aria-hidden="true" />
                  <span>Reading receipts</span><span className="skeleton-line" aria-hidden="true" />
                </li>
                <li className={`progress-step ${progress.claimUi}`}>
                  <span className="step-dot" aria-hidden="true" />
                  <span>Checking totals and policy</span><span className="skeleton-line" aria-hidden="true" />
                </li>
              </ol>
            </section>
          )}

          {phase === "resolve" && (
            <>
              <Render
                cards={visibleCards}
                onAction={handleAction}
                selectedActions={selectedActions}
              />
              {isClaimAll && (
                <section className="card card-warning" role="status">
                  <p className="card-message" style={{ marginBottom: 0 }}>
                    Full amount claimed. Excess Rs {claim?.excess ?? "0.00"} flagged for approver
                    review.
                  </p>
                </section>
              )}
              <div className="actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={submitting}
                  aria-label="Confirm and submit claim"
                  onClick={handleConfirmSubmit}
                >
                  {submitting ? "Submitting…" : "Confirm and submit"}
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={submitting}
                  aria-label="Start over"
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
              <div className="done-summary">
                <div className="metrics">
                  <div className="metric">
                    <div className="metric-label">Claim ID</div>
                    <div className="metric-value success-id">{savedId}</div>
                  </div>
                  <div className="metric">
                    <div className="metric-label">Total reimbursable</div>
                    <div className="metric-value accent">
                      Rs {claim?.reimbursable ?? "0.00"}
                    </div>
                  </div>
                </div>
                <p className="card-message" style={{ marginBottom: 0 }}>
                  {doneHandlingText}
                </p>
                {!isClaimAll && transfers.length > 0 ? (
                  <ul className="transfer-list" aria-label="Who pays whom">
                    {transfers.map((t, index) => (
                      <li
                        key={`${t.from_person}-${t.to_person}-${index}`}
                        className="transfer-row"
                      >
                        <span className="transfer-who">
                          {t.from_person}
                          <span className="transfer-arrow">→</span>
                          {t.to_person}
                        </span>
                        <span className="transfer-amount">Rs {t.amount}</span>
                      </li>
                    ))}
                  </ul>
                ) : !isClaimAll ? (
                  <p className="muted" style={{ margin: 0 }}>
                    No transfers needed.
                  </p>
                ) : null}
              </div>
              <button
                type="button"
                className="btn btn-primary"
                aria-label="Start over"
                onClick={handleStartOver}
              >
                Start over
              </button>
            </section>
          )}
        </section>
      </div>
      )}
    </main>
  );
}
