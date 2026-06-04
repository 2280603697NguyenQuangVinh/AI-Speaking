import { useEffect, useRef } from 'react';

export function usePoll(
  fn: () => Promise<boolean>,
  intervalMs: number,
  active: boolean
) {
  const fnRef = useRef(fn);
  fnRef.current = fn;

  useEffect(() => {
    if (!active) return;
    let stopped = false;

    const run = async () => {
      while (!stopped) {
        const done = await fnRef.current();
        if (done || stopped) break;
        await new Promise((r) => setTimeout(r, intervalMs));
      }
    };

    run();
    return () => { stopped = true; };
  }, [active, intervalMs]);
}
