export function SettlementList({ transfers = [] }) {
  return (
    <section className="card" aria-label="Settlement">
      <p className="card-label">Settlement</p>
      <ul className="transfer-list">
        {transfers.map((t, index) => (
          <li key={`${t.from}-${t.to}-${index}`} className="transfer-row">
            <span className="transfer-who">
              {t.from}
              <span className="transfer-arrow">→</span>
              {t.to}
            </span>
            <span className="transfer-amount">Rs {t.amount}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
