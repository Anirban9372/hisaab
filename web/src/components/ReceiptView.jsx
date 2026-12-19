export function ReceiptView({ image, highlight }) {
  const isImageUrl =
    typeof image === "string" &&
    (image.startsWith("data:") || image.startsWith("blob:") || image.startsWith("http"));

  let boxStyle = null;
  if (Array.isArray(highlight) && highlight.length === 4) {
    const [x1, y1, x2, y2] = highlight;
    boxStyle = {
      left: `${x1 * 100}%`,
      top: `${y1 * 100}%`,
      width: `${(x2 - x1) * 100}%`,
      height: `${(y2 - y1) * 100}%`,
    };
  }

  return (
    <section className="card" aria-label="Receipt">
      <p className="card-label">Receipt</p>
      {isImageUrl ? (
        <div className="receipt-frame">
          <img className="receipt-img" src={image} alt="Uploaded receipt" />
          {boxStyle && <div className="receipt-highlight" style={boxStyle} />}
        </div>
      ) : (
        <p className="muted">{image || "No receipt image attached."}</p>
      )}
    </section>
  );
}
