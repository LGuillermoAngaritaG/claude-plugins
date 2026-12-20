import {registerRoot} from 'remotion';
import {defsIn, rootOf} from './Root';

// Every video folder (src/videos/<series>/<id>/), found by webpack. This entry is for `remotion studio`.
// The scripts bundle one video at a time instead, so one broken video cannot block the others.
declare const require: {
  context(directory: string, recursive: boolean, match: RegExp): {
    keys(): string[];
    (file: string): Record<string, unknown>;
  };
};
const ctx = require.context('./videos', true, /^\.\/[^/]+\/[^/]+\/index\.tsx$/);

registerRoot(rootOf(ctx.keys().flatMap((k) => defsIn(ctx(k), k.split('/')[1]))));
