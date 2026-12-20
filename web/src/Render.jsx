import { ErrorCard } from "./components/ErrorCard.jsx";
import { REGISTRY } from "./registry.js";

const CARD_CAPTIONS = {
  status_banner: "The receipt total did not match its items.",
  allocation_table: "Each item and its tax are assigned in exact paise.",
  confirm_card: "You are over the meals cap, so this needs your decision.",
  claim_summary: "Computed in exact paise after applying the meals cap.",
  settlement_list: "Minimal transfers so everyone settles up.",
  receipt_view: "Original uploaded photo for quick reference.",
};

export function Render({ cards = [], onAction, selectedActions = {} }) {
  return (
    <div className="stack">
      {cards.map((card, index) => {
        const name = card?.component;
        const Component = typeof name === "string" ? REGISTRY[name] : null;
        const caption = CARD_CAPTIONS[name];
        const delayStyle = { "--card-index": index };

        if (!Component) {
          return (
            <div key={`unknown-${index}`} className="card-animate" style={delayStyle}>
              <ErrorCard message={`Unknown component: ${String(name)}`} />
            </div>
          );
        }

        const props = card.props || {};
        return (
          <div key={`${name}-${index}`} className="card-animate" style={delayStyle}>
            {name === "confirm_card" ? (
              <Component
                {...props}
                selectedAction={selectedActions[props.field]}
                onAction={onAction}
              />
            ) : (
              <Component {...props} />
            )}
            {caption && <p className="card-caption">{caption}</p>}
          </div>
        );
      })}
    </div>
  );
}
