import React from 'react';
import type {SceneProps} from '../engine';

type Questions = {scenes: {id: string; lines: string[]}[]};
type Card = React.FC<{t: number; b: number[]; dur: number; n: number; text: string; size?: number}>;

/** Bind the series' own Ask layout to a question in the approved script.
 * Keep one copy of the wording. Reordering chapters cannot change the link. */
export const questionCard = (Ask: Card, script: Questions, id: string): React.FC<SceneProps> => {
  const n = Number(/^(?:ask|q)(\d+)$/.exec(id)?.[1]);
  const lines = script.scenes.find((scene) => scene.id === id)?.lines;
  const text = lines?.[0]?.match(/^Question [^.]+\.\s+(.+)$/)?.[1]?.trim();
  if (!n || !text || lines?.length !== 2 || !lines[1].trim()) {
    throw new Error('Expected a two-line question card with a pause for ' + id);
  }
  const size = text.split(/\s+/).length > 30 ? 50 : undefined;
  return ({t, b, dur}) => <Ask t={t} b={b} dur={dur} n={n} text={text} size={size} />;
};
