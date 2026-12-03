// Home — "AI Hub". The central landing for AI-powered actions: the four AI
// tools as a card grid, plus a "For You" strip of quick, personalized starting
// points. Honest shortcuts (not a fabricated feed) that get the user into an AI
// task in one tap.

import { Link } from "react-router-dom";
import Hub from "../components/Hub.jsx";
import Icon from "../components/icons.jsx";
import { NAV_GROUPS } from "../components/navGroups.jsx";
import { useApp } from "../context/AppContext.jsx";
import { useFeatures } from "../features.js";

const AI = NAV_GROUPS.find((g) => g.key === "ai");

function forYou(user) {
  // Suggestions keyed to what the user has (or hasn't) set up yet, so the strip
  // feels personal without inventing data.
  const items = [];
  if (!user?.goal) {
    items.push({ to: "/goal", icon: "target", text: "Set your goal and get a roadmap" });
  } else {
    items.push({ to: "/lessons", icon: "bookOpen", text: `Continue toward: ${user.goal}` });
  }
  items.push(
    { to: "/discover", icon: "sparkle", text: "Discover new skills to learn" },
    { to: "/coach", icon: "brain", text: "Ask the AI coach a question" },
    { to: "/matches", icon: "compass", text: "Find a partner to swap skills with" },
    { to: "/sessions", icon: "calendar", text: "Book a 1-on-1 practice session" },
    { to: "/scanner", icon: "scan", text: "Get feedback on your resume or code" },
    { to: "/flashcards", icon: "cards", text: "Review today's flashcards" },
    { to: "/challenges", icon: "bolt", text: "Take today's challenge" },
  );
  return items;
}

export default function AiHub() {
  const { user } = useApp();
  const { pathEnabled } = useFeatures();
  const suggestions = forYou(user).filter((s) => pathEnabled(s.to));

  return (
    <Hub title="AI Hub" tagline={AI.tagline} links={AI.links} accent="ai">
      <section className="foryou" aria-label="For you">
        <h2 className="foryou-title">For you</h2>
        <div className="foryou-strip">
          {suggestions.map((s) => (
            <Link key={s.to + s.text} to={s.to} className="foryou-card">
              <span className="foryou-ic" aria-hidden="true"><Icon name={s.icon} size={22} /></span>
              <span className="foryou-text">{s.text}</span>
            </Link>
          ))}
        </div>
      </section>
    </Hub>
  );
}
