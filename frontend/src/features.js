// Feature release switches (frontend side). The server's GET /features is the
// source of truth for which built features are held back for a later update;
// see backend/app/features.py. Until it answers, DEFAULT_DISABLED (the launch
// lineup) applies so held-back features never flash into view.

import { useSyncExternalStore } from "react";
import { api } from "./api/client.js";

const DEFAULT_DISABLED = [
  "academy", "buddies", "challenges", "community", "discover", "elite", "feed",
  "flashcards", "meetups", "partners", "rooms", "scanner", "stream", "translate",
  "twin", "verify",
];

export const FEATURE_LABELS = {
  academy: "Skill Academy",
  buddies: "Buddies",
  challenges: "Challenges",
  community: "Community groups",
  discover: "Discover",
  elite: "the Elite plan",
  feed: "the activity feed",
  flashcards: "Flashcards",
  meetups: "Meetups",
  partners: "Partners",
  rooms: "Live practice rooms",
  scanner: "Scanner",
  stream: "Lesson stream",
  translate: "Translate",
  twin: "AI Twin",
  verify: "Skill verification",
};

// Page route -> the feature it belongs to.
const ROUTE_FEATURES = {
  "/academy": "academy",
  "/buddies": "buddies",
  "/challenges": "challenges",
  "/community": "community",
  "/discover": "discover",
  "/feed": "feed",
  "/flashcards": "flashcards",
  "/meetups": "meetups",
  "/partners": "partners",
  "/rooms": "rooms",
  "/scanner": "scanner",
  "/stream": "stream",
  "/translate": "translate",
  "/twin": "twin",
  "/verify": "verify",
};

let disabled = new Set(DEFAULT_DISABLED);
let requested = false;
const listeners = new Set();

function load() {
  if (requested) return;
  requested = true;
  Promise.resolve()
    .then(() => api.features())
    .then((res) => {
      disabled = new Set(res.disabled || []);
      listeners.forEach((l) => l());
    })
    .catch(() => {
      requested = false; // keep the launch defaults; retry on next subscribe
    });
}

function subscribe(listener) {
  listeners.add(listener);
  load();
  return () => listeners.delete(listener);
}

const snapshot = () => disabled;

/** The feature a route belongs to, or null for always-on routes. */
export function featureForPath(path) {
  if (!path) return null;
  const base = "/" + (path.split(/[?#]/)[0].split("/")[1] || "");
  return ROUTE_FEATURES[base] ?? null;
}

/** Hook: `enabled(key)` and `pathEnabled(to)` against the live switch list. */
export function useFeatures() {
  const off = useSyncExternalStore(subscribe, snapshot, snapshot);
  const enabled = (key) => !key || !off.has(key);
  return {
    enabled,
    pathEnabled: (to) => enabled(featureForPath(to)),
  };
}

// Test hook: reset module state between tests.
export function __setDisabledForTests(keys) {
  disabled = new Set(keys);
  requested = true;
  listeners.forEach((l) => l());
}
