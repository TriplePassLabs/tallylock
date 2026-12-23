import { test } from 'node:test';
import assert from 'node:assert/strict';
import { crc32 as known } from 'node:zlib';
import { crc32, isZip, receiptInZip, ZipError } from '../../web/verify/zip.js';
import { zipOf } from './helpers/make_zip.mjs';

const LIMIT = 1000;
const text = (s) => new TextEncoder().encode(s);
const [RECEIPT, OTHER] = [{ name: 'tallylock-release-684f2ce3.tallylock.json', data: text('{"a receipt": "é"}') }, { name: 'tallylock-release-gate.json', data: text('{}') }];
const open = (files, more) => receiptInZip(zipOf(files, more), LIMIT);
const says = (files, words, more) => assert.rejects(open(files, more), (e) => e instanceof ZipError && words.test(e.message));
const DAMAGED = /^This \.zip is damaged or not complete\. Download it again\.$/;

test('the one receipt of a zip, stored or deflated, with the sizes in front of the data or behind it', async () => {
  for (const how of [{}, { deflate: true }, { deflate: true, behind: true }, { behind: true }, { comment: 'PK\u0005\u0006 and more' }, { comment: `PK\u0005\u0006${' '.repeat(30)}` }, { extra: 9 }]) {
    const got = await open([OTHER, { ...RECEIPT, ...how }], how);
    assert.deepEqual([Buffer.from(got.bytes).toString(), got.name, got.others], [Buffer.from(RECEIPT.data).toString(), RECEIPT.name, 1], JSON.stringify(how));
  }
  // Alone, in a folder, beside the shadow files of a Mac, and with a name that is not UTF-8.
  assert.equal((await open([RECEIPT])).others, 0);
  const mac = await open([{ name: 'x/' }, { ...RECEIPT, name: 'x/y.tallylock.json' }, { name: '__MACOSX/x/._y.tallylock.json', data: text('?') }]);
  assert.deepEqual([mac.name, mac.others], ['x/y.tallylock.json', 1]);
  assert.equal((await open([{ ...RECEIPT, raw: Uint8Array.of(0xff, ...text('.tallylock.json')) }])).name, '\ufffd.tallylock.json');
});

test('no receipt, more than one, or one that this page does not unpack: it says so', async () => {
  await says([OTHER], /^This \.zip holds no receipt\. The name of a receipt file ends with \.tallylock\.json\.$/);
  await says([], /holds no receipt/);
  await says([RECEIPT, { ...RECEIPT, name: 'b.tallylock.json' }], /^This \.zip holds 2 receipts\. Unpack it, and choose one of them\.$/);
  await says([{ ...RECEIPT, flags: 1 }], /locked with a password/);
  await says([{ ...RECEIPT, method: 9 }], /does not read this kind of \.zip/);
  // At the limit, and one byte over it. A size that lies is caught while unpacking.
  assert.equal((await open([{ name: 'a.tallylock.json', data: new Uint8Array(LIMIT), deflate: true }])).bytes.length, LIMIT);
  await says([{ name: 'a.tallylock.json', data: new Uint8Array(LIMIT + 1), deflate: true }], /larger than 0\.00095367431640625 MB, more than this page checks/);
  await says([{ ...RECEIPT, deflate: true, size: 5 }], DAMAGED);
  await says([{ ...RECEIPT, deflate: true, size: 900 }], DAMAGED);
  await says([{ ...RECEIPT, size: 5 }], DAMAGED);
  await says([{ ...RECEIPT, deflate: true, packed: Uint8Array.of(7, 7, 7) }], DAMAGED);
  await says([{ ...RECEIPT, sum: 1 }], DAMAGED);
  await says([{ ...RECEIPT, deflate: true, sum: 1 }], DAMAGED);
});

test('a zip that was cut or changed never gives a receipt with other bytes, and never another error', async () => {
  const whole = zipOf([OTHER, { ...RECEIPT, deflate: true, behind: true }]);
  assert.ok(isZip(whole) && isZip(zipOf([])));
  for (const b of [[], [0x50], [0x50, 0x4b, 1, 2], text('{"a": 1}')]) assert.ok(!isZip(Uint8Array.from(b)));
  for (let n = 0; n < whole.length; n += 1) await assert.rejects(receiptInZip(whole.slice(0, n), LIMIT), ZipError, `${n} bytes`);
  let good = 0;
  for (let i = 0; i < whole.length; i += 1) {
    for (const bit of [1, 0x80]) {
      const b = whole.slice();
      b[i] ^= bit;
      try {
        const got = await receiptInZip(b, LIMIT);
        assert.deepEqual(Buffer.from(got.bytes), Buffer.from(RECEIPT.data), `${i}`);
        good += 1;
      } catch (e) {
        assert.ok(e instanceof ZipError, `${i}: ${e.stack}`);
      }
    }
  }
  assert.ok(good > 100, 'most fields of a zip change nothing here');
  // Every entry of the list has its mark, also one that holds no receipt, and the list ends where the end record says.
  const edited = (words, change) => {
    const b = Buffer.from(whole);
    return assert.rejects(receiptInZip(new Uint8Array(change(b, b.length - 22) ?? b), LIMIT), (e) => e instanceof ZipError && words.test(e.message));
  };
  await edited(DAMAGED, (b) => { b[b.indexOf(Uint8Array.of(0x50, 0x4b, 1, 2))] ^= 1; });
  await edited(DAMAGED, (b, end) => {
    b.writeUInt32LE(b.readUInt32LE(end + 12) + 5, end + 12);
    return Buffer.concat([b.subarray(0, end), Buffer.alloc(5), b.subarray(end)]);
  });
  // A zip in several parts, and one whose numbers need 64 bits.
  const other = /does not read this kind of \.zip/;
  await edited(other, (b, end) => { b.writeUInt16LE(1, end + 8); });
  await edited(other, (b, end) => { b.writeUInt32LE(0xffff_ffff, end + 16); });
  await edited(other, (b, end) => { b.fill(255, end + 8, end + 12); });
});

test('the checksum, against another implementation', () => {
  for (const b of [new Uint8Array(0), RECEIPT.data, Uint8Array.from({ length: 5000 }, (_, i) => (i * i) % 256)]) assert.equal(crc32(b), known(b));
});
