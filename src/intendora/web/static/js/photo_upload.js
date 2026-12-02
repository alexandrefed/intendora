// A person's photo for a Goal's square: cropped square on a canvas (about 512 px) and re-encoded as a JPEG, so no hidden data (place, time,
// camera) ever leaves the page. `squareJpeg` makes the bytes; `sendPhoto` POSTs them to the node and answers like a write: {ok, answer} or {ok: false, message}.
import { announce } from "./api.js";

const SIDE = 512;
const QUALITY = 0.85;
const NOT_READ = "That picture could not be read. Choose a JPEG or PNG photo.";
const NOT_SAVED = "That did not save. Try again.";

export async function squareJpeg(file) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch (_) {
    return null;
  }
  const side = Math.min(bitmap.width, bitmap.height);
  const out = Math.min(SIDE, side);
  const canvas = document.createElement("canvas");
  canvas.width = out;
  canvas.height = out;
  canvas.getContext("2d").drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, out, out);
  bitmap.close?.();
  return new Promise((done) => canvas.toBlob(done, "image/jpeg", QUALITY));
}

export async function sendPhoto(nodeId, file) {
  const blob = await squareJpeg(file);
  if (!blob) return { ok: false, message: NOT_READ };
  const headers = { "Content-Type": "image/jpeg" };
  const token = document.querySelector('meta[name="intendora-csrf"]')?.getAttribute("content");
  if (token) headers["Intendora-CSRF"] = token;
  let response;
  try {
    response = await fetch(`/api/node/${encodeURIComponent(nodeId)}/image`, { method: "POST", headers, credentials: "same-origin", body: await blob.arrayBuffer() });
  } catch (_) {
    return { ok: false, message: NOT_SAVED };
  }
  let answer = null;
  try {
    answer = await response.json();
  } catch (_) {
    answer = null;
  }
  if (answer && answer.ok === true && response.ok) {
    announce(answer);
    return { ok: true, answer };
  }
  const text = typeof answer?.error?.message === "string" ? answer.error.message.trim() : "";
  return { ok: false, message: text || NOT_SAVED };
}
