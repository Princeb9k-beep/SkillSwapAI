// Learn — "Academy Stream". Your learning surface: courses, lessons, flashcards,
// challenges, progress, and social learning, as a card grid — fronted by a
// featured entry into the immersive, Reels-style lesson Stream.

import { Link } from "react-router-dom";
import Hub from "../components/Hub.jsx";
import Icon from "../components/icons.jsx";
import { NAV_GROUPS } from "../components/navGroups.jsx";
import { useFeatures } from "../features.js";

const G = NAV_GROUPS.find((g) => g.key === "learn");

export default function LearnHub() {
  const { enabled } = useFeatures();
  const showDiscover = enabled("discover");
  const showStream = enabled("stream");
  return (
    <Hub title="Learn" tagline={G.tagline} links={G.links} accent="learn">
      {(showDiscover || showStream) && (
      <div className="stream-feature-row">
        {showDiscover && (
        <Link to="/discover" className="stream-feature stream-feature-disco">
          <span className="stream-feature-emoji" aria-hidden="true"><Icon name="sparkle" size={20} /></span>
          <span className="stream-feature-body">
            <span className="stream-feature-title">Discover skills</span>
            <span className="stream-feature-desc">
              Swipe skills TikTok-style — learn it, or add what you know.
            </span>
          </span>
          <span className="stream-feature-go" aria-hidden="true">›</span>
        </Link>
        )}
        {showStream && (
        <Link to="/stream" className="stream-feature">
          <span className="stream-feature-emoji" aria-hidden="true"><Icon name="play" size={20} /></span>
          <span className="stream-feature-body">
            <span className="stream-feature-title">Today's Stream</span>
            <span className="stream-feature-desc">
              Swipe through today's lessons, Reels-style.
            </span>
          </span>
          <span className="stream-feature-go" aria-hidden="true">›</span>
        </Link>
        )}
      </div>
      )}
    </Hub>
  );
}
