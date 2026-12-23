// A small zip for tests. files: {name, data, deflate?, behind?, flags?, method?, size?, sum?, packed?, raw?}. behind: the sizes stand behind the data,
// as in the files that GitHub hands out. size, sum, packed and raw replace the true size,
// the checksum, the packed bytes and the bytes of the name.
import { crc32, deflateRawSync } from 'node:zlib';

export function zipOf(files, { comment = '', extra = 0 } = {}) {
  const parts = [];
  const directory = [];
  let at = 0;
  const add = (list, ...chunks) => { for (const c of chunks) list.push(c); };
  const head = (fields) => Buffer.concat(fields.map(([value, bytes]) => { const b = Buffer.alloc(bytes); b.writeUIntLE(value, 0, bytes); return b; }));
  for (const f of files) {
    const data = f.data ?? new Uint8Array(0);
    const name = Buffer.from(f.raw ?? f.name);
    const packed = Buffer.from(f.packed ?? (f.deflate ? deflateRawSync(data) : data));
    const sum = f.sum ?? crc32(data);
    const [flags, method, size] = [(f.flags ?? 0) | (f.behind ? 8 : 0), f.method ?? (f.deflate ? 8 : 0), f.size ?? data.length];
    const local = Buffer.concat([head([[0x04034b50, 4], [20, 2], [flags, 2], [method, 2], [0, 4], [f.behind ? 0 : sum, 4], [f.behind ? 0 : packed.length, 4], [f.behind ? 0 : size, 4], [name.length, 2], [extra, 2]]), name, Buffer.alloc(extra)]);
    const behind = f.behind ? head([[0x08074b50, 4], [sum, 4], [packed.length, 4], [size, 4]]) : Buffer.alloc(0);
    add(directory, head([[0x02014b50, 4], [20, 2], [20, 2], [flags, 2], [method, 2], [0, 4], [sum, 4], [packed.length, 4], [size, 4], [name.length, 2], [extra, 2], [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]]), name, Buffer.alloc(extra));
    add(parts, local, packed, behind);
    at += local.length + packed.length + behind.length;
  }
  const middle = Buffer.concat(directory);
  const note = Buffer.from(comment);
  return new Uint8Array(Buffer.concat([...parts, middle, head([[0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [middle.length, 4], [at, 4], [note.length, 2]]), note]));
}
