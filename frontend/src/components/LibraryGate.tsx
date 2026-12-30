import { useEffect, useState, type ReactNode } from "react";
import { Spinner } from "@/components/common";
import { loadLibrary } from "@/lib/library";

const RETRY_MS = 1000;
// `make web` starts the page before the backend, so don't call that a problem.
const PATIENCE_MS = 10_000;

/** Shows the app once the user's projects and options are loaded. */
export function LibraryGate({ children }: { children: ReactNode }) {
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const startedAt = Date.now();
    const attempt = () =>
      loadLibrary()
        .then(() => !cancelled && setLoaded(true))
        .catch((e: unknown) => {
          if (cancelled) return;
          // A network failure is a TypeError. Any other error is the backend's own message.
          if (!(e instanceof TypeError)) setProblem(e instanceof Error ? e.message : String(e));
          else if (Date.now() - startedAt > PATIENCE_MS) setProblem("Can't reach Scribe's back end. Still trying…");
          timer = setTimeout(attempt, RETRY_MS);
        });
    void attempt();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  if (loaded) return children;
  return (
    <div className="flex h-screen w-screen items-center justify-center bg-app-bg p-6 text-foreground">
      {problem ? <p className="max-w-md text-center text-sm">{problem}</p> : <Spinner />}
    </div>
  );
}
