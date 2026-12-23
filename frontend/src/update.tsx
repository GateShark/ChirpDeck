import { useEffect, useRef, useState } from "react";
import * as api from "./api";
import type { ServerHealth, UpdateProgress, UpdateStatus } from "./types";

const UPDATED_KEY = "chirpdeck-updated-notice";

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function badgeLabel(status: UpdateStatus | null, fallbackVersion: string, notice: string): string {
  if (notice) return notice;
  if (!status) return "Checking for updates…";
  if (status.update_available) return "Update available";
  if (status.state === "up_to_date" || status.state === "ahead") return `You're up to date (v${status.version || fallbackVersion})`;
  if (status.state === "offline") return "Couldn't check just now";
  return "Updates";
}

function badgeTone(status: UpdateStatus | null, notice: string): string {
  if (notice) return "ok";
  if (!status) return "";
  if (status.update_available) return "update";
  if (status.state === "up_to_date" || status.state === "ahead") return "ok";
  return "";
}

export function UpdateIndicator({ fallbackVersion }: { fallbackVersion: string }) {
  const [status, setStatus] = useState<UpdateStatus | null>(null);
  const [progress, setProgress] = useState<UpdateProgress | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [problem, setProblem] = useState("");
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancel = false;
    const pending = sessionStorage.getItem(UPDATED_KEY) === "1";
    api.updateStatus()
      .then((body) => {
        if (cancel) return;
        setStatus(body);
        setProblem("");
        if (pending) {
          sessionStorage.removeItem(UPDATED_KEY);
          const short = body.current_commit?.short;
          setNotice(short ? `Updated to v${body.version} (${short})` : `Updated to v${body.version}`);
          setOpen(true);
        }
      })
      .catch((err: unknown) => {
        if (cancel) return;
        setProblem(err instanceof Error ? err.message : "ChirpDeck couldn't check for updates.");
      });
    return () => {
      cancel = true;
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function refresh(force: boolean) {
    setProblem("");
    try {
      setStatus(await api.updateStatus(force));
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "ChirpDeck couldn't check for updates.");
    }
  }

  async function waitForRestart(before: ServerHealth | null) {
    const deadline = Date.now() + 120000;
    while (Date.now() < deadline) {
      try {
        const health = await api.serverHealth();
        if (!before || health.pid !== before.pid) {
          window.location.reload();
          return;
        }
      } catch {
        before = null;
      }
      await sleep(800);
    }
    setProblem("ChirpDeck is taking a while to come back. Refresh this page in a moment.");
    setBusy(false);
  }

  async function apply() {
    setBusy(true);
    setProblem("");
    let before: ServerHealth | null = null;
    try {
      before = await api.serverHealth();
    } catch {
      before = null;
    }
    try {
      await api.applyUpdate();
    } catch (err) {
      setProblem(err instanceof Error ? err.message : "ChirpDeck didn't update.");
      setBusy(false);
      return;
    }
    const started = Date.now();
    while (Date.now() - started < 15 * 60 * 1000) {
      try {
        const step = await api.updateProgress();
        setProgress(step);
        if (step.error) {
          setProblem(step.error);
          setBusy(false);
          return;
        }
        if (step.restarting) {
          sessionStorage.setItem(UPDATED_KEY, "1");
          await waitForRestart(before);
          return;
        }
        if (step.done && !step.running) {
          setProblem("");
          if (step.label) setNotice(step.label);
          setBusy(false);
          await refresh(true);
          return;
        }
      } catch {
        sessionStorage.setItem(UPDATED_KEY, "1");
        await waitForRestart(null);
        return;
      }
      await sleep(800);
    }
    setProblem("The update is still going. You can leave this page open.");
    setBusy(false);
  }

  const label = badgeLabel(status, fallbackVersion, notice);
  const tone = badgeTone(status, notice);
  const version = status?.version || fallbackVersion;

  return (
    <div className="update-wrap" ref={wrapRef}>
      <button
        className={tone ? `badge update-badge ${tone}` : "badge update-badge"}
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen((value) => !value)}
      >
        <span className="dot" />
        {label}
      </button>
      {open ? (
        <div className="update-pop" role="dialog" aria-label="ChirpDeck updates">
          <h2>{notice || "ChirpDeck updates"}</h2>
          {status ? (
            <>
              <p>
                <strong>This copy.</strong> v{version}
                {status.current_commit ? ` · ${status.current_commit.short}` : ""}
              </p>
              <p>
                <strong>Newest.</strong>{" "}
                {status.latest_commit
                  ? `${status.latest_commit.short}${status.latest_commit.message ? ` — ${status.latest_commit.message}` : ""}`
                  : status.latest_release
                    ? status.latest_release.tag
                    : "Not known yet."}
              </p>
              {status.latest_release ? (
                <p><strong>Latest release.</strong> {status.latest_release.tag}</p>
              ) : null}
              <p>{status.message}</p>
              {status.incoming.length ? (
                <>
                  <p><strong>What's new</strong></p>
                  <ul className="update-log">
                    {status.incoming.map((item) => <li key={item.hash}>{item.message}</li>)}
                  </ul>
                </>
              ) : null}
            </>
          ) : (
            <p>{problem || "Checking for updates…"}</p>
          )}
          {problem && status ? <p>{problem}</p> : null}
          {busy && progress ? (
            <ul className="update-log">
              {progress.log.map((line, index) => (
                <li key={`${index}-${line}`} className={index === progress.log.length - 1 ? "on" : ""}>{line}</li>
              ))}
            </ul>
          ) : null}
          <div className="update-actions">
            <button className="linkish" type="button" onClick={() => void refresh(true)}>Check again</button>
          </div>
          {status?.update_available && status.can_update ? (
            <button className="btn primary update-now" type="button" disabled={busy} onClick={() => void apply()}>
              {busy ? "Updating…" : "Update now"}
            </button>
          ) : null}
          {status?.update_available && !status.can_update && status.download_url ? (
            <a className="btn primary update-now" href={status.download_url} target="_blank" rel="noreferrer">
              Download ChirpDeck Setup
            </a>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
