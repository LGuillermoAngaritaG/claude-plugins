import type {Word} from '../engine';

// Match check.cue_key. Preserve signs, separators and units in values such as −1.5%.
const key = (text: string) => text.toLowerCase().replace(/^[!?:;…¿¡"'“”‘’]+|[.,!?:;…¿¡"'“”‘’]+$/gu, '');

/** An exact spoken anchor for a drawing or sound. Line and occurrence count from zero.
 * The planner pins the words of a repeated line, never the seconds. A retake
 * can change every timestamp without moving the cue to a different word. */
export const cueAt = (words: Word[][], line: number, word: string, ...occurrence: [] | [number, string]) => {
  const row = words[line] ?? [];
  const token = key(word);
  const hits = row.filter((w) => key(w.w) === token);
  const [n = 0, expected] = occurrence;
  const invalid = expected === undefined ? hits.length !== 1 : row.map((w) => key(w.w)).join(' ') !== expected;
  if (!Number.isInteger(line) || line < 0 || !/[\p{L}\p{N}]/u.test(token) || /\s/u.test(word) || invalid
      || !Number.isInteger(n) || n < 0 || !Number.isFinite(hits[n]?.at) || hits[n].at < 0) {
    throw new Error('Check cue "' + word + '" in line ' + line + ' against the current alignment (' + hits.length + ' exact matches).');
  }
  return hits[n].at;
};

/** The same spoken words in a different order need a new look at the drawing. */
export const cueOrder = (...starts: number[]) => {
  if (starts.some((at, i) => !Number.isFinite(at) || (i > 0 && at <= starts[i - 1]))) {
    throw new Error('Check the reveal order against the current alignment.');
  }
};

/** A retake can leave too little time for a counter or bar to reach its actual value. */
export const cueHold = (at: number, end: number, seconds: number) => {
  if (!Number.isFinite(end - at) || !(end - at + 1e-8 >= seconds)) {
    throw new Error('Leave at least ' + seconds + ' seconds for this reveal before the cut.');
  }
};
