// Shown on the route of a feature that's built but held back for a later
// update (see features.js) — e.g. an old notification or bookmark pointing at it.

import { Link } from "react-router-dom";
import Icon from "./icons.jsx";
import { FEATURE_LABELS } from "../features.js";

export default function ComingSoon({ feature }) {
  const name = FEATURE_LABELS[feature] || "This feature";
  return (
    <section className="coming-soon">
      <div className="card coming-soon-card">
        <span className="coming-soon-ic" aria-hidden="true">
          <Icon name="sparkle" size={22} />
        </span>
        <h1>Coming soon</h1>
        <p className="muted">
          We're putting the finishing touches on {name}. It's arriving in a future
          update — thanks for your patience.
        </p>
        <Link className="btn btn-primary" to="/">
          Back to home
        </Link>
      </div>
    </section>
  );
}
