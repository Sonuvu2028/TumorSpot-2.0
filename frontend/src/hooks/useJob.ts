import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText } from "../services/api";
import type { Job } from "../types";

/** Starts a background job and follows its progress until it finishes. */
export function useJob(onDone?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  const stop = () => {
    if (timer.current) window.clearInterval(timer.current);
    timer.current = null;
  };

  const start = useCallback(async (launch: () => Promise<Job>) => {
    stop();
    setError(null);
    try {
      const first = await launch();
      setJob(first);
      timer.current = window.setInterval(async () => {
        try {
          const j = await api.job(first.job_id);
          setJob(j);
          if (j.status === "completed" || j.status === "failed") {
            stop();
            doneRef.current?.(j);
          }
        } catch (e) {
          setError(errorText(e));
          stop();
        }
      }, 1000);
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => stop, []);
  const running = !!job && (job.status === "queued" || job.status === "running");
  return { job, error, running, start };
}
