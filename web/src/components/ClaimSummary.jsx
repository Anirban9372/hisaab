export function ClaimSummary({ reimbursable, excess }) {
  return (
    <section className="card" aria-label="Claim summary">
      <p className="card-label">Claim summary</p>
      <div className="metrics">
        <div className="metric">
          <div className="metric-label">Reimbursable</div>
          <div className="metric-value accent">Rs {reimbursable}</div>
        </div>
        <div className="metric">
          <div className="metric-label">Excess</div>
          <div className="metric-value">Rs {excess}</div>
        </div>
      </div>
    </section>
  );
}
