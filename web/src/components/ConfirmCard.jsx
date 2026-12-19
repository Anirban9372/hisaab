const ACTION_LABELS = {
  split: "Split excess",
  claim_all: "Claim all",
};

export function ConfirmCard({ field, message, actions = [], selectedAction, onAction }) {
  return (
    <section className="card card-confirm" aria-label="Decision needed">
      <p className="card-label">Decision needed</p>
      <p className="card-message">{message}</p>
      <div className="actions">
        {actions.map((action) => {
          const isSelected = selectedAction === action;
          return (
            <button
              key={action}
              type="button"
              className={`btn ${isSelected ? "btn-selected" : ""}`}
              onClick={() => onAction?.(field, action)}
            >
              {ACTION_LABELS[action] || action}
            </button>
          );
        })}
      </div>
    </section>
  );
}
