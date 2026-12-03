// Public marketing landing page shown to logged-out visitors. Sells the product
// before the sign-in wall. CTAs flip the logged-out shell into the Auth form.

import Icon from "../components/icons.jsx";
import { useFeatures } from "../features.js";

// Each slot shows its first card whose feature is live, so the page never
// advertises something held back for a later update (see features.js).
const FEATURE_SLOTS = [
  [{ icon: "handshake", title: "AI skill matching", text: "Get paired with people who can teach what you want — and learn what you can teach. A dating app for learning." }],
  [{ icon: "brain", title: "Your 24/7 AI coach", text: "Ask anything, get a step-by-step study plan, and get unstuck any time of day." }],
  [
    { feature: "rooms", icon: "video", title: "Live practice rooms", text: "Video sessions with screen-share and shared notes — practice with a real partner, not just an app." },
    { icon: "calendar", title: "1-on-1 practice sessions", text: "Book time with a real partner to practice together — not just another app you scroll." },
  ],
  [
    { feature: "buddies", icon: "flame", title: "Streaks, leagues & buddies", text: "Daily goals, weekly leagues, and a shared streak with a partner keep you showing up." },
    { icon: "flame", title: "Streaks & leagues", text: "Daily goals, XP, and weekly leagues keep you showing up — with a Monday recap of your progress." },
  ],
  [
    { feature: "verify", icon: "shieldCheck", title: "Get verified & certified", text: "Prove your skills with peer or AI assessments, and earn shareable course certificates." },
    { icon: "coin", title: "Earn by teaching", text: "Offer tutoring or courses on the marketplace and get paid straight to your bank." },
  ],
  [
    { feature: "flashcards", icon: "cards", title: "AI flashcards & lessons", text: "Turn anything into spaced-repetition flashcards and AI-written daily lessons toward your goal." },
    { icon: "bookOpen", title: "AI lessons & roadmap", text: "Tell us your goal and get a personal roadmap plus AI-written daily lessons to get there." },
  ],
];

const STEPS = [
  { n: 1, title: "Add your skills", text: "List what you can teach and what you want to learn." },
  { n: 2, title: "Meet your match", text: "We rank complementary partners by compatibility." },
  { n: 3, title: "Learn & level up", text: "Swap skills, chat, book sessions, and build a streak." },
];

export default function Landing({ onSignup, onLogin }) {
  const { enabled } = useFeatures();
  const features = FEATURE_SLOTS.map((slot) => slot.find((c) => enabled(c.feature)));
  return (
    <div className="landing">
      <header className="landing-nav">
        <span className="landing-brand">SkillSwap<span className="brand-ai">AI</span></span>
        <button type="button" className="btn btn-ghost" onClick={onLogin}>Sign in</button>
      </header>

      <section className="landing-hero">
        <div className="landing-hero-copy">
          <h1 className="landing-title">Swap skills, <span className="landing-accent">not cash.</span></h1>
          <p className="landing-sub">
            Teach what you know, learn what you want — with AI matching, a personal AI coach,
            live practice, and a community that keeps you going. Free to start.
          </p>
          <div className="landing-cta">
            <button type="button" className="btn btn-primary btn-lg" onClick={onSignup}>
              Get started free
            </button>
            <button type="button" className="btn btn-lg" onClick={onLogin}>
              I already have an account
            </button>
          </div>
          <p className="landing-note muted">No credit card. Learn your first skill this week.</p>
        </div>

        {/* Desktop-only product preview — a stylized skill match. Hidden on
            phones/tablets, where the hero is a single centered column. */}
        <div className="landing-hero-visual" aria-hidden="true">
          <div className="lhv-card">
            <div className="lhv-row">
              <span className="lhv-avatar">A</span>
              <span className="lhv-swap"><Icon name="handshake" size={18} /></span>
              <span className="lhv-avatar lhv-avatar-alt">B</span>
              <span className="lhv-score">92%</span>
            </div>
            <div className="lhv-line"><span className="lhv-tag">Teaches you</span> Python, SQL</div>
            <div className="lhv-line"><span className="lhv-tag">You teach</span> Guitar</div>
            <div className="lhv-cta">Say hi</div>
          </div>
          <div className="lhv-chip lhv-chip-1"><Icon name="flame" size={15} /> 7-day streak</div>
          {enabled("verify") ? (
            <div className="lhv-chip lhv-chip-2"><Icon name="shieldCheck" size={15} /> Verified: React</div>
          ) : (
            <div className="lhv-chip lhv-chip-2"><Icon name="calendar" size={15} /> Session booked</div>
          )}
        </div>
      </section>

      <section className="landing-steps">
        {STEPS.map((s) => (
          <div key={s.n} className="landing-step">
            <span className="landing-step-n">{s.n}</span>
            <div className="landing-step-body">
              <h3>{s.title}</h3>
              <p className="muted">{s.text}</p>
            </div>
          </div>
        ))}
      </section>

      <section className="landing-features">
        <h2>Everything you need to actually follow through</h2>
        <div className="landing-feature-grid">
          {features.map((f) => (
            <div key={f.title} className="landing-feature card">
              <span className="landing-feature-icon" aria-hidden="true"><Icon name={f.icon} size={26} /></span>
              <h3>{f.title}</h3>
              <p className="muted">{f.text}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="landing-final">
        <h2>Start learning by teaching.</h2>
        <button type="button" className="btn btn-primary btn-lg" onClick={onSignup}>
          Create your free account
        </button>
      </section>

      <footer className="landing-footer muted">
        <div>SkillSwap AI · Swap skills, not cash.</div>
        <div className="landing-footer-links">
          <a href="/privacy">Privacy</a> · <a href="/terms">Terms</a>
        </div>
      </footer>
    </div>
  );
}
