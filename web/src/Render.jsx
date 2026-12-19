import { ErrorCard } from "./components/ErrorCard.jsx";
import { REGISTRY } from "./registry.js";

export function Render({ cards = [], onAction, selectedActions = {} }) {
  return (
    <div className="stack">
      {cards.map((card, index) => {
        const name = card?.component;
        const Component = typeof name === "string" ? REGISTRY[name] : null;
        if (!Component) {
          return (
            <ErrorCard
              key={`unknown-${index}`}
              message={`Unknown component: ${String(name)}`}
            />
          );
        }
        const props = card.props || {};
        if (name === "confirm_card") {
          return (
            <Component
              key={`${name}-${index}`}
              {...props}
              selectedAction={selectedActions[props.field]}
              onAction={onAction}
            />
          );
        }
        return <Component key={`${name}-${index}`} {...props} />;
      })}
    </div>
  );
}
