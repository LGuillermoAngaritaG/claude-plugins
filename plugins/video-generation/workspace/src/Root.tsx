import React from 'react';
import {Composition} from 'remotion';
import {FPS, Video, VideoDef, frames, scoreFor} from './engine';
import {H, W} from './kit';

/** The video definitions a module exports, whatever they are named, tagged with the series folder they live in. */
export const defsIn = (mod: Record<string, unknown>, series: string) =>
  Object.values(mod)
    .filter((v): v is VideoDef => typeof v === 'object' && v !== null && 'scenes' in v && 'script' in v)
    .map((def) => ({def, series}));

/** A Remotion root with one composition per video, named `<series>-<id>`. */
export const rootOf = (videos: {def: VideoDef; series: string}[], clock?: {id: string; expected: string; score?: boolean}): React.FC => {
  // One component per video: scene components are functions, so they cannot travel as props.
  const comps = videos.map(({def, series}) => {
    const expected = clock?.id === def.id ? clock.expected : undefined;
    const calculateMetadata = clock?.score && expected ? () => {
      // A cue may depend on render-only input. If selection cannot resolve
      // it, let the ordinary render report any real composition errors.
      try { return {props: {mixed: scoreFor(def, series, expected)}}; }
      catch { return {props: {}}; }
    } : undefined;
    return {id: series + '-' + def.id, def, expected, Comp: ({mixed}: {mixed?: string}) =>
      <Video def={def} series={series} expected={expected} mixed={calculateMetadata ? mixed : undefined} />,
      calculateMetadata};
  });
  return () => (
    <>
      {comps.map(({id, def, expected, Comp, calculateMetadata}) => (
        <Composition key={id} id={id} component={Comp} calculateMetadata={calculateMetadata} durationInFrames={frames(def, expected)} fps={FPS} width={def.look?.w ?? W} height={def.look?.h ?? H} />
      ))}
    </>
  );
};
