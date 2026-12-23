"use client";

import { useEffect, useRef } from "react";

export type Progress = {
  id: string;
  status: string;
  progress: Record<string, unknown> | null;
  stats: Record<string, number> | null;
  version: number;
};

export function useEventStream(
  url: string | null,
  onProgress: (data: Progress) => void,
  onDone?: () => void,
) {
  const progress = useRef(onProgress);
  const done = useRef(onDone);
  useEffect(() => {
    progress.current = onProgress;
    done.current = onDone;
  });
  useEffect(() => {
    if (!url || typeof EventSource === "undefined") return;
    const source = new EventSource(url, { withCredentials: true });
    source.addEventListener("progress", (event) => {
      try {
        progress.current(JSON.parse((event as MessageEvent<string>).data) as Progress);
      } catch {
        return;
      }
    });
    const finish = () => {
      source.close();
      done.current?.();
    };
    source.addEventListener("done", finish);
    source.addEventListener("gone", finish);
    return () => source.close();
  }, [url]);
}
