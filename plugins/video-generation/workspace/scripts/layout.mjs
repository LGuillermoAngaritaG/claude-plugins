// Pure checks for one measured frame. No renderer, browser or session state.
// A text box is as tall as its line, which is taller than the ink: `cut` takes that slack off.
const cut = (b, k) => ({...b, y0: b.y0 + b.size * k, y1: b.y1 - b.size * k});
const meet = (a, b, gap) => Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) > gap && Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) > gap;
// Without a look (the math videos) the canvas is 1920 x 1080 and the heading line may sit above the safe area.
export const problems = (boxes, look, fullTimeline, measurements = null) => {
  const found = [];
  const {w, h, safe: [x0, y0, x1, y1], minText} = look.safe ? look : {w: 1920, h: 1080, safe: [80, 160, 1840, 1050], minText: 28};
  // Keep the detector's ink thresholds independent of the untrimmed screen
  // coordinates. A moving or scaled parent can change the latter every frame.
  const report = (issue, a, b = null, limit = null) => {
    found.push(issue);
    if (!measurements) return;
    const bounds = (r) => [r.x0, r.y0, r.x1, r.y1].map((n) => Math.round(n * 10) / 10);
    if (b) {
      measurements.push({issue, boxes: [bounds(a), bounds(b)]});
    } else {
      measurements.push({issue, boxes: [bounds(a)], limit});
    }
  };
  for (const [i, a] of boxes.entries()) {
    if (a.offstage) {
      found.push(`cut at the stage edge, half faded (move the camera or the part): "${a.text}"`);
      continue;
    }
    const ink = cut(a, 0.12);
    const head = !look.safe && ink.y1 <= 150 && ink.y0 >= 40;
    if (ink.x0 < 0 || ink.x1 > w || ink.y0 < 0 || ink.y1 > h) report(`cut by the canvas: "${a.text}"`, a, null, [0, 0, w, h]);
    else if (ink.x0 < x0 || ink.x1 > x1 || ink.y1 > y1 || (ink.y0 < y0 && !head)) report(`outside the safe area: "${a.text}"`, a, null, [x0, head ? 40 : y0, x1, head ? 150 : y1]);
    if (a.struck) found.push(`a line runs through text: "${a.text}"`);
    if (a.size < minText) found.push(`${Math.round(a.size)} px text, the smallest that reads is ${minText}: "${a.text}"`);
    else if (a.small < minText * 0.78) found.push(`has ${Math.round(a.small)} px parts (a small \\frac? use \\dfrac, a/b or a bigger size): "${a.text}"`);
    if (a.o < 0.4 && fullTimeline) found.push(`dimmed to ${a.o.toFixed(2)}, hard to read: "${a.text}"`);
    for (const b of boxes.slice(i + 1).filter((b) => !b.offstage)) {
      if (meet(ink, cut(b, 0.12), 3)) report(`text on text: "${a.text}" and "${b.text}"`, a, b);
      else if (meet(cut(a, 0.06), cut(b, 0.06), 2)) report(`text too close to text: "${a.text}" and "${b.text}"`, a, b);
    }
  }
  return found;
};

// Two tag lines that cross each other (they may share no more than an end).
const cross = ([a, b, c, d], [e, f, g, h]) => {
  const side = (x1, y1, x2, y2, x, y) => Math.sign((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1));
  return side(a, b, c, d, e, f) * side(a, b, c, d, g, h) < 0 && side(e, f, g, h, a, b) * side(e, f, g, h, c, d) < 0;
};
export const crossings = (lines) =>
  lines.flatMap((l, i) => lines.slice(i + 1).filter((m) => cross(l.at, m.at)).map((m) => `tag lines cross: "${l.text}" and "${m.text}"`));

const UNITS = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
const TENS = 'twenty thirty forty fifty sixty seventy eighty ninety'.split(' ');
/** The numbers a text holds, as digits and as words ("one hundred" is 100), as plain numbers. */
export const numbersIn = (text) => {
  const out = new Set((text.match(/\d[\d,]*(?:\.\d+)?/g) ?? []).map((n) => Number(n.replace(/,/g, ''))));
  let n = null;
  for (const w of [...text.toLowerCase().replace(/-/g, ' ').split(/[^a-z]+/), '']) {
    const u = UNITS.indexOf(w);
    const t = TENS.indexOf(w);
    if (u >= 0) n = (n ?? 0) + u;
    else if (t >= 0) n = (n ?? 0) + 20 + 10 * t;
    else if (w === 'hundred' || w === 'thousand') n = (n || 1) * (w === 'hundred' ? 100 : 1000);
    else if (n !== null) out.add(n), (n = null);
  }
  return out;
};
