export function StatusBanner({ level = "warning", text }) {
  const cls = level === "warning" ? "card card-warning" : "card";
  return (
    <section className={cls} role="status">
      <p className="card-label">{level === "warning" ? "Check required" : "Notice"}</p>
      <p className="card-message" style={{ marginBottom: 0 }}>
        {text}
      </p>
    </section>
  );
}
