import { useEffect, useState, type VideoHTMLAttributes } from "react";

// How long a video may take to read its metadata before it gets its controls
// anyway. A load that slow is what the browser's loading spinner is for, and a
// browser that never fetches (a data saver, a preload it chose to ignore)
// would otherwise leave a video nobody can start.
const CONTROLS_FALLBACK_MS = 1000;

type InlineVideoProps = Omit<VideoHTMLAttributes<HTMLVideoElement>, "controls" | "src"> & { src: string };

// A `<video>` with the browser's own controls, without the loading spinner
// every mount used to show.
//
// Chromium's controls start a loading panel as soon as an element that has
// `controls` begins to load, and hide it only at the end of the panel's
// animation cycle, so even a local file that reads its metadata in a few
// milliseconds wore a spinner for about a second each time it mounted (a
// chat reopened, a Files preview selected). The element is rendered without
// `controls` and gets them once its metadata is in, or once the load has
// failed, so a video that cannot load still shows the browser's own error
// state. Everything else passes through, `preload` included.
export function InlineVideo({ src, onLoadedMetadata, onError, ...rest }: InlineVideoProps) {
  // The src the controls were added for: a new src is a new load.
  const [readyFor, setReadyFor] = useState<string | null>(null);
  const ready = readyFor === src;
  useEffect(() => {
    if (ready) return;
    const timer = window.setTimeout(() => setReadyFor(src), CONTROLS_FALLBACK_MS);
    return () => window.clearTimeout(timer);
  }, [src, ready]);
  return (
    <video
      {...rest}
      src={src}
      controls={ready}
      onLoadedMetadata={(e) => {
        setReadyFor(src);
        onLoadedMetadata?.(e);
      }}
      onError={(e) => {
        setReadyFor(src);
        onError?.(e);
      }}
    />
  );
}
