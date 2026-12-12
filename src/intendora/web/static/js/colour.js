// The page's one colour model: the Oklab mix and the WCAG contrast, giving the same numbers as src/intendora/colour.py.
// No token colour is typed here: the caller passes the values in.

const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const gam = (c) => {
  c = Math.min(1, Math.max(0, c));
  return c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055;
};

function toLab(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => lin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

const byte = (c) => Math.min(255, Math.max(0, Math.floor(gam(c) * 255 + 0.5)));

function linearRgb(L, a, b) {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
}

function fromLab([L, a, b]) {
  const rgb = linearRgb(L, a, b);
  return `#${rgb.map((c) => byte(c).toString(16).toUpperCase().padStart(2, "0")).join("")}`;
}

const clamp = (level) => Math.min(1, Math.max(0, level));

export function mix(startHex, endHex, level) {
  level = clamp(level);
  if (level === 0) return startHex.toUpperCase();
  if (level === 1) return endHex.toUpperCase();
  const a = toLab(startHex);
  const b = toLab(endHex);
  return fromLab(a.map((x, i) => x + (b[i] - x) * level));
}

// The ramp stop (0 reddest ... 4 green) of a counted square, the same rule as colour.py ramp_index; null when it has no count today.
export function rampIndex(priority, done, target) {
  if (!(target > 0)) return null;
  if (done >= target) return 4;
  const start = priority === "iu" ? 0 : 1;
  const room = 4 - start;
  return start + (target <= room ? done : Math.floor((done * room) / target));
}

export function wallOklab(faceHex, amount) {
  const [L0, a, b] = toLab(faceHex);
  return [Math.max(0, L0 - amount), a, b];
}

export function wall(faceHex, amount) {
  return fromLab(wallOklab(faceHex, amount));
}

export function height(level) {
  return Math.round(2 + 3 * clamp(level));
}

const luminance = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => lin(parseInt(hex.slice(i, i + 2), 16) / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

// WCAG 2.x contrast ratio, symmetric.
export function contrast(a, b) {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

// A colour with an opacity, as an eight-digit hex.
export function withAlpha(hex, alpha) {
  return hex.slice(0, 7) + Math.round(clamp(alpha) * 255).toString(16).toUpperCase().padStart(2, "0");
}
