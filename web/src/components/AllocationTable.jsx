export function AllocationTable({ rows = [] }) {
  return (
    <section className="card" aria-label="Item allocation">
      <p className="card-label">Item allocation</p>
      <ul className="transfer-list">
        {rows.map((row) => (
          <li key={row.person} className="transfer-row">
            <span className="transfer-who">{row.person}</span>
            <span className="transfer-amount">
              Rs {row.total} <small>(before tax Rs {row.pre_tax}, tax Rs {row.tax})</small>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
