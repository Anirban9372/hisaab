export function ErrorCard({ message }) {
  return (
    <section className="card card-error" role="alert">
      <p className="card-label">Error</p>
      <p className="card-message" style={{ marginBottom: 0 }}>
        {message}
      </p>
    </section>
  );
}
