// Draws the page's icons: five tally marks on the page's accent colour, full bleed, so every
// platform can cut its own corners. Writes web/verify/icon-192.png, icon-512.png and apple-touch-icon.png.
// Usage: node tests/js/gen/make_icons.mjs [--check]
import { readFileSync, writeFileSync } from 'node:fs';
import { crc32, deflateSync, inflateSync } from 'node:zlib';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'web', 'verify');
export const ICONS = { 'icon-192.png': 192, 'icon-512.png': 512, 'apple-touch-icon.png': 180 };
const BACK = [0x1f, 0x5f, 0xa8];
const MARK = [0xfb, 0xfb, 0xf9];
const GRID = 4;
// Strokes in the unit square, inside the middle 80% a round mask keeps: [x1, y1, x2, y2].
const STROKES = [[0.31, 0.29, 0.31, 0.71], [0.437, 0.29, 0.437, 0.71], [0.563, 0.29, 0.563, 0.71], [0.69, 0.29, 0.69, 0.71], [0.2, 0.62, 0.8, 0.38]];
const HALF = 0.031;

function inside(x, y) {
  return STROKES.some(([x1, y1, x2, y2]) => {
    const [dx, dy] = [x2 - x1, y2 - y1];
    const t = Math.min(1, Math.max(0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(x - x1 - t * dx, y - y1 - t * dy) <= HALF;
  });
}

// Rows of 4-bit palette indexes: 0 is the background, 15 the mark, the steps between smooth the edge.
function pixels(size) {
  const row = 1 + Math.ceil(size / 2);
  const out = Buffer.alloc(row * size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let hit = 0;
      for (let k = 0; k < GRID * GRID; k++) hit += inside((x + ((k % GRID) + 0.5) / GRID) / size, (y + (Math.floor(k / GRID) + 0.5) / GRID) / size);
      const v = Math.round((hit * 15) / (GRID * GRID));
      out[row * y + 1 + (x >> 1)] |= x % 2 ? v : v << 4;
    }
  }
  return out;
}

const palette = Buffer.from(Array.from({ length: 16 }, (_, i) => BACK.map((c, k) => Math.round(c + ((MARK[k] - c) * i) / 15))).flat());

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

function header(size) {
  const h = Buffer.alloc(13);
  h.writeUInt32BE(size, 0);
  h.writeUInt32BE(size, 4);
  h.set([4, 3, 0, 0, 0], 8);
  return h;
}

export function render(size) {
  return Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), chunk('IHDR', header(size)), chunk('PLTE', palette),
    chunk('IDAT', deflateSync(pixels(size), { level: 9 })), chunk('IEND', Buffer.alloc(0))]);
}

// Compares the picture, not the bytes: zlib versions compress differently.
export function matches(png, size) {
  let data = null;
  const kinds = [];
  for (let at = 8; at < png.length;) {
    const n = png.readUInt32BE(at);
    const type = png.toString('latin1', at + 4, at + 8);
    const body = png.subarray(at + 8, at + 8 + n);
    kinds.push(type);
    if (type === 'IHDR' && !body.equals(header(size))) return false;
    if (type === 'PLTE' && !body.equals(palette)) return false;
    if (type === 'IDAT') data = inflateSync(body);
    at += n + 12;
  }
  return kinds.join() === 'IHDR,PLTE,IDAT,IEND' && data.equals(pixels(size));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  for (const [name, size] of Object.entries(ICONS)) {
    const file = join(WEB, name);
    if (process.argv.includes('--check')) {
      if (!matches(readFileSync(file), size)) throw new Error(`${name} differs from the generator`);
    } else writeFileSync(file, render(size));
  }
}
