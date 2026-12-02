// The icon suggested from a Goal's title. The table is the 69 common goals of docs/research/2026-11-24-common-goals-and-icons.md (the
// research note lives in the planning folder), each with its one goal icon. A title that is exactly one of them (any case) gets that icon;
// any other title gets, at most, the icon of the one listed goal it shares the most words with. Suggesting writes nothing.
const BY_TITLE = {
  "be happier": "smiley",
  "be more productive at work": "kanban",
  "build a morning routine": "coffee",
  "build an emergency fund": "umbrella",
  "buy a home": "key",
  "cook at home": "cooking-pot",
  "declutter and organise": "broom",
  "do more for the environment": "recycle",
  "draw or paint": "palette",
  "drink less alcohol": "wine",
  "drink more water": "drop",
  "earn more money": "money",
  "eat healthier": "carrot",
  "eat less sugar": "cookie",
  "exercise more": "barbell",
  "find my purpose": "map-trifold",
  "finish a course or degree": "certificate",
  "get a new job": "identification-badge",
  "get married": "champagne",
  "get promoted": "ladder-simple",
  "give to charity": "hand-coins",
  "have children": "baby-carriage",
  "hike or climb a mountain": "mountains",
  "improve a relationship or find love": "heart-straight",
  "improve physical health": "stethoscope",
  "join a club or team": "soccer-ball",
  "keep a journal": "notebook",
  "learn a language": "translate",
  "learn an instrument": "piano-keys",
  "learn to code": "terminal-window",
  "leave my comfort zone": "door-open",
  "live by my values": "scales",
  "lose weight": "pants",
  "make a budget": "calculator",
  "make new friends": "hand-waving",
  "manage stress": "wind",
  "meditate": "flower-lotus",
  "meet new people": "handshake",
  "mentor someone": "chalkboard-teacher",
  "move house": "package",
  "pay off debt": "credit-card",
  "plan my days": "list-checks",
  "pray more": "hands-praying",
  "quit smoking": "cigarette-slash",
  "read more books": "book-open-text",
  "renovate or decorate": "paint-roller",
  "rest and slow down": "couch",
  "run a race or marathon": "person-simple-run",
  "save for retirement": "coins",
  "save more money": "piggy-bank",
  "say yes to invitations": "ticket",
  "see friends more": "cheers",
  "share my work": "broadcast",
  "sleep 7 to 8 hours": "bed",
  "spend more time with family": "users-three",
  "spend time in nature": "tree",
  "start a business": "storefront",
  "stay in touch": "phone-call",
  "take up photography": "camera",
  "talk to someone": "chats-circle",
  "travel more": "suitcase-rolling",
  "try an extreme sport": "parachute",
  "use my phone less": "device-mobile",
  "visit a faraway place": "globe-hemisphere-east",
  "volunteer": "hand-heart",
  "wake up earlier": "sun-horizon",
  "walk more": "footprints",
  "wind down at night": "lamp",
  "write a book": "pen-nib",
};

const SMALL = new Set(["a", "an", "the", "my", "to", "of", "and", "or", "in", "on", "for", "at", "more", "less", "time", "with", "new", "up"]);
const words = (text) => (String(text).toLowerCase().match(/[a-z]+/g) || []).filter((w) => w.length > 2 && !SMALL.has(w));

export function suggestIcon(title) {
  const key = String(title || "").trim().toLowerCase();
  if (BY_TITLE[key]) return BY_TITLE[key];
  const have = new Set(words(key));
  let best = null;
  let bestScore = 0;
  let tie = false;
  for (const [known, icon] of Object.entries(BY_TITLE)) {
    const score = words(known).filter((w) => have.has(w)).length;
    if (score > bestScore) {
      best = icon;
      bestScore = score;
      tie = false;
    } else if (score === bestScore && score > 0 && icon !== best) tie = true;
  }
  return bestScore > 0 && !tie ? best : null;
}
