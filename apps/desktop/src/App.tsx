import { useCallback, useEffect, useMemo, useState } from "react";
import { Alignment, Fit, Layout, useRive } from "@rive-app/react-canvas";
import "./styles.css";

type DesktopInfo = {
  apiBaseUrl: string;
  platform: string;
};

type TaskPayload = {
  task: Task | null;
};

type Task = {
  objective: string;
  status: string;
  next_action: string;
  blocker: string;
};

type LoadState = "loading" | "ready" | "error";

const riveSource = import.meta.env.VITE_BLOB_RIVE_URL ?? "/blob.riv";

export default function App() {
  const [desktopInfo, setDesktopInfo] = useState<DesktopInfo | null>(null);
  const [taskPayload, setTaskPayload] = useState<TaskPayload | null>(null);
  const [loadState, setLoadState] = useState<LoadState>("loading");
  const [error, setError] = useState("");

  const { RiveComponent } = useRive({
    src: riveSource,
    autoplay: true,
    layout: new Layout({
      fit: Fit.Contain,
      alignment: Alignment.Center
    })
  });

  const refresh = useCallback(async () => {
    setLoadState("loading");
    setError("");
    try {
      const [info, task] = await Promise.all([
        window.blobDesktop.getAppInfo(),
        window.blobDesktop.getJson<TaskPayload>("/v1/task")
      ]);
      setDesktopInfo(info);
      setTaskPayload(task);
      setLoadState("ready");
    } catch (caught) {
      setLoadState("error");
      setError(caught instanceof Error ? caught.message : "Blob API unavailable.");
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const currentTask = taskPayload?.task ?? null;
  const statusText = useMemo(() => {
    if (loadState === "error") {
      return "offline";
    }

    if (currentTask?.blocker) {
      return "blocked";
    }

    return currentTask?.status ?? "listening";
  }, [currentTask, loadState]);
  const caption = currentTask?.next_action || currentTask?.objective || "Listening";

  return (
    <main className="overlay-shell" aria-label="Blob desktop overlay">
      <section className="blob-orb" aria-label={`Blob is ${statusText}`}>
        <div className="rive-stage" aria-hidden="true">
          <RiveComponent />
        </div>
        <div className={`status-dot status-dot-${loadState}`} />
      </section>

      <section className="micro-caption" aria-live="polite">
        <span>{statusText}</span>
        <p>{loadState === "error" ? error : caption}</p>
      </section>

      <nav className="overlay-controls" aria-label="Window controls">
        <button type="button" onClick={() => void refresh()} aria-label="Refresh Blob state">
          Refresh
        </button>
        <button
          type="button"
          onClick={() => void window.blobDesktop.closeWindow()}
          aria-label="Close Blob"
        >
          Close
        </button>
      </nav>

      <p className="dev-footnote">
        {desktopInfo?.platform ?? "desktop"} · transparent overlay · Rive:
        {riveSource}
      </p>
    </main>
  );
}
