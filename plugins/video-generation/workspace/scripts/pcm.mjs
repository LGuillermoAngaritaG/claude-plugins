// Supply safe end times for ordinary local WAVs. Leave compressed, malformed
// or unusual inputs unbounded, exactly as in the player. Never decode samples.
import {closeSync, fstatSync, openSync, readdirSync, readSync} from 'node:fs';

export const pcmSeconds = (path) => {
  const fd = openSync(path, 'r');
  try {
    const size = fstatSync(fd).size;
    const h = Buffer.alloc(36);
    if (readSync(fd, h, 0, 36, 0) !== 36 || h.toString('latin1', 0, 4) !== 'RIFF'
        || h.readUInt32LE(4) + 8 !== size || h.toString('latin1', 8, 16) !== 'WAVEfmt '
        || h.readUInt32LE(16) !== 16 || h.readUInt16LE(20) !== 1 || h.readUInt16LE(34) !== 16) return;
    const channels = h.readUInt16LE(22), rate = h.readUInt32LE(24), stride = h.readUInt16LE(32);
    if (![1, 2].includes(channels) || !rate || stride !== 2 * channels || h.readUInt32LE(28) !== rate * stride) return;
    // FFmpeg and field recordings often put LIST and other chunks before data.
    let offset = 36;
    for (let count = 0; count < 128 && offset + 8 <= size; count++) {
      if (readSync(fd, h, 0, 8, offset) !== 8) return;
      const n = h.readUInt32LE(4);
      const tag = h.toString('latin1', 0, 4);
      if (tag === 'fmt ') return;
      if (tag === 'data') return n > 0 && n % stride === 0 && offset + 8 + n === size ? n / stride / rate : undefined;
      offset += 8 + n + (n % 2);
    }
  } finally {
    closeSync(fd);
  }
};

export const audioDurations = (video) => {
  const lengths = {};
  for (const dir of ['sfx', 'audio/' + video]) {
    let names;
    try {
      names = readdirSync('public/' + dir, {recursive: true, encoding: 'utf8'});
    } catch {
      continue;
    }
    for (const name of names) {
      if (!name.endsWith('.wav')) continue;
      const src = dir + '/' + name;
      try {
        const seconds = pcmSeconds('public/' + src);
        if (seconds) lengths[src] = seconds;
      } catch {
        // Missing media still fails in the renderer with the original file name.
      }
    }
  }
  return lengths;
};
