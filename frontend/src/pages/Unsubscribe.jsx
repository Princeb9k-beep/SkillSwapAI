// Landing page for the weekly digest's unsubscribe link (/unsubscribe?token=…).
// One click: it consumes the token on load and works signed in or out.

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client.js";
import { useApp } from "../context/AppContext.jsx";

export default function Unsubscribe() {
  const { isAuthed, updateUser } = useApp();
  const [status, setStatus] = useState("working"); // working | ok | error
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return; // guard React 18 double-invoke in dev
    ran.current = true;
    const token = new URLSearchParams(window.location.search).get("token");
    if (!token) {
      setStatus("error");
      return;
    }
    api
      .digestUnsubscribe(token)
      .then(() => {
        setStatus("ok");
        if (isAuthed) updateUser({ weekly_digest: false });
      })
      .catch(() => setStatus("error"));
  }, [isAuthed, updateUser]);

  return (
    <section className="verify-email-page">
      <div className="card verify-email-card">
        <div className="brand-lg">
          SkillSwap<span className="brand-ai">AI</span>
        </div>
        {status === "working" && <p className="muted">Updating your email preferences…</p>}
        {status === "ok" && (
          <>
            <h1>You're unsubscribed</h1>
            <p className="muted">
              You won't get the weekly digest anymore. You can turn it back on anytime in
              Settings.
            </p>
            <Link className="btn btn-primary" to="/">
              {isAuthed ? "Go to the app" : "Sign in"}
            </Link>
          </>
        )}
        {status === "error" && (
          <>
            <h1>Link expired</h1>
            <p className="muted">
              This unsubscribe link is invalid or has expired. Sign in and turn off the
              weekly digest in Settings instead.
            </p>
            <Link className="btn btn-primary" to="/">
              Go to sign in
            </Link>
          </>
        )}
      </div>
    </section>
  );
}
