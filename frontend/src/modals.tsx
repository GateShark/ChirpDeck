import { useEffect, useState } from "react";
import * as api from "./api";
import { useDeck } from "./deck";
import { formatMHz } from "./format";
import type { BackupLocation, CableReport, ClonePreview, PortReport, RadioProgress } from "./types";

function elapsedLabel(ms: number): string {
  return `${(Math.max(0, ms) / 1000).toFixed(1)}s`;
}

export function TransferBar({ inset = false }: { inset?: boolean }) {
  const deck = useDeck();
  const snap: RadioProgress | null = deck.transfer;
  if (!snap) return null;
  const indeterminate = snap.percent == null;
  const percent = indeterminate ? null : Math.max(0, Math.min(100, snap.percent ?? 0));
  const status = snap.stage || snap.message || "Working…";
  const detail = snap.message && snap.message !== snap.stage ? snap.message : "";
  return (
    <div className={inset ? "transfer inset no-print" : "transfer no-print"} role="status" aria-live="polite">
      <div className="transfer-row">
        <strong>{status}</strong>
        <span className="transfer-pct">{indeterminate ? "Working…" : `${percent}%`}</span>
        <span className="muted">{elapsedLabel(snap.elapsed_ms)}</span>
      </div>
      {detail ? <p className="transfer-detail muted">{detail}</p> : null}
      <div
        className={indeterminate ? "transfer-track indeterminate" : "transfer-track"}
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : percent ?? 0}
        aria-valuetext={indeterminate ? "Connecting" : `${percent}%`}
      >
        <div className="transfer-fill" style={indeterminate ? undefined : { width: `${percent}%` }} />
      </div>
    </div>
  );
}

function probeOk(result: { ok?: boolean; opened?: boolean }): boolean {
  if (typeof result.ok === "boolean") return result.ok;
  return result.opened === true;
}

function textOf(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}

export function Modals() {
  const { modal } = useDeck();
  if (!modal) return null;
  return (
    <>
      {modal === "cable" ? <CableModal /> : null}
      {modal === "diff" ? <DiffModal /> : null}
      {modal === "port" ? <PortModal /> : null}
      {modal === "backups" ? <BackupDrawer /> : null}
    </>
  );
}

function CableModal() {
  const deck = useDeck();
  const [report, setReport] = useState<CableReport | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancel = false;
    setBusy(true);
    api.testCable(deck.port)
      .then((result) => {
        if (cancel) return;
        setReport(result);
        if (result.ports.length) deck.refreshPorts();
      })
      .catch((err: unknown) => deck.notify(textOf(err)))
      .finally(() => {
        if (!cancel) setBusy(false);
      });
    return () => {
      cancel = true;
    };
  }, [deck.port]);

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) deck.openModal(null); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="cable-title">
        <h2 id="cable-title">Test cable</h2>
        <p className="muted">{busy ? "Checking serial ports…" : report?.summary}</p>
        {report ? (
          <>
            <p><span className="badge">{report.platform_label}</span> {report.dialout.message}</p>
            {report.dialout.fix ? <p className="mono">{report.dialout.fix}</p> : null}
            {report.open_result ? <p className={probeOk(report.open_result) ? "badge probe-status ok" : "badge probe-status bad"}>{report.open_result.detail || report.open_result.message || (probeOk(report.open_result) ? "Port opened." : "Port did not open.")}</p> : null}
            <div className="list" style={{ marginTop: 10 }}>
              {report.ports.map((item) => (
                <div className="list-row" key={item.device}>
                  <div>
                    <strong className="mono">{item.device}</strong>
                    <div className="muted">{item.chipset}{item.description ? ` · ${item.description}` : ""}</div>
                    <div className="muted">{item.access.detail || (item.likely_programming_cable ? "Looks like a programming cable." : "Serial device")}</div>
                  </div>
                  <button className="btn small" type="button" onClick={() => deck.setPort(item.device)}>Use</button>
                </div>
              ))}
              {!report.ports.length ? <p>No COM or ttyUSB/ttyACM device is visible. Plug in the cable and test again.</p> : null}
            </div>
            <ul className="checklist">
              {report.checklist.map((item) => (
                <li key={item.id}>
                  <strong>{item.ok === true ? "Pass" : item.ok === false ? "Check" : "Confirm"} · {item.label}</strong>
                  <div className="muted">{item.detail}</div>
                </li>
              ))}
            </ul>
          </>
        ) : null}
        <div className="modal-actions">
          <button className="btn" type="button" onClick={() => deck.openModal(null)}>Close</button>
          <button className="btn primary" type="button" onClick={() => { setReport(null); void api.testCable(deck.port).then(setReport).catch((err: unknown) => deck.notify(textOf(err))); }}>Test again</button>
        </div>
      </div>
    </div>
  );
}

function DiffModal() {
  const deck = useDeck();
  const [preview, setPreview] = useState<ClonePreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [writing, setWriting] = useState(false);

  useEffect(() => {
    let cancel = false;
    setBusy(true);
    api.clonePreview(deck.radioId, deck.channels, deck.settings)
      .then((result) => {
        if (!cancel) setPreview(result);
      })
      .catch((err: unknown) => deck.notify(textOf(err)))
      .finally(() => {
        if (!cancel) setBusy(false);
      });
    return () => {
      cancel = true;
    };
  }, [deck.radioId]);

  const diff = preview?.diff;

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) deck.openModal(null); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="diff-title">
        <h2 id="diff-title">Pre-flash diff</h2>
        <TransferBar inset />
        <p className="muted">{busy ? "Comparing with the last backup…" : preview?.message}</p>
        {preview?.simulated ? (
          <div className="callout">Offline / demo engine. Confirming saves a timestamped backup and does not write the radio.</div>
        ) : (
          <div className="callout">Live CHIRP driver. Confirming writes this lineup to {deck.port || "the selected port"} after saving a pre-flash backup.</div>
        )}
        {diff ? (
          <>
            <div className="diff-block">
              <strong>Added ({diff.added.length})</strong>
              <ul>{diff.added.map((channel) => <li key={`a-${channel.slot}`}>{channel.slot} · {channel.name} · {formatMHz(channel.freq_mhz)}</li>)}</ul>
            </div>
            <div className="diff-block">
              <strong>Removed ({diff.removed.length})</strong>
              <ul>{diff.removed.map((channel) => <li key={`r-${channel.slot}`}>{channel.slot} · {channel.name} · {formatMHz(channel.freq_mhz)}</li>)}</ul>
            </div>
            <div className="diff-block">
              <strong>Changed ({diff.changed.length})</strong>
              <ul>
                {diff.changed.map((change) => (
                  <li key={`c-${change.slot}`}>
                    Slot {change.slot} {change.name}: {change.changes.map((field) => `${field.label} ${field.before} → ${field.after}`).join("; ")}
                  </li>
                ))}
              </ul>
            </div>
            {diff.settings_changed.length ? (
              <div className="diff-block">
                <strong>Settings</strong>
                <ul>{diff.settings_changed.map((field) => <li key={field.field}>{field.label}: {field.before} → {field.after}</li>)}</ul>
              </div>
            ) : null}
          </>
        ) : null}
        {preview && !preview.ready ? (
          <div className="diff-block">
            <strong>Fix these before flashing</strong>
            <ul>{preview.issues.filter((issue) => issue.level === "error").map((issue) => <li key={`${issue.slot}-${issue.code}`}>{issue.message}</li>)}</ul>
          </div>
        ) : null}
        <div className="modal-actions">
          <button className="btn" type="button" onClick={() => deck.openModal(null)}>Cancel</button>
          <button
            className="btn primary"
            type="button"
            disabled={!preview?.ready || writing || deck.transferring}
            onClick={() => {
              setWriting(true);
              void deck.uploadRadio().finally(() => setWriting(false));
            }}
          >
            {preview?.simulated ? "Save pre-flash backup" : "Write to radio"}
          </button>
        </div>
      </div>
    </div>
  );
}

function PortModal() {
  const deck = useDeck();
  const choices = [...deck.radios].sort((a, b) => Number(b.features_verified) - Number(a.features_verified) || a.label.localeCompare(b.label));
  const fallback = choices.find((radio) => radio.id !== deck.radioId)?.id || choices[0]?.id || "";
  const [target, setTarget] = useState(fallback);
  const [report, setReport] = useState<PortReport | null>(null);

  useEffect(() => {
    if (!target) return;
    let cancel = false;
    api.port(deck.channels, deck.radioId, target)
      .then((result) => {
        if (!cancel) setReport(result);
      })
      .catch((err: unknown) => deck.notify(textOf(err)));
    return () => {
      cancel = true;
    };
  }, [target, deck.radioId]);

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) deck.openModal(null); }}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="port-title">
        <h2 id="port-title">Port to another radio</h2>
        <p className="muted">Names are trimmed to the target length, power levels are mapped, and out-of-band channels stay visible as warnings.</p>
        <label className="field">
          <span>Target radio</span>
          <select value={target} onChange={(event) => setTarget(event.target.value)}>
            {choices.map((radio) => <option key={radio.id} value={radio.id}>{radio.label}</option>)}
          </select>
        </label>
        {report ? (
          <>
            <p>{report.summary}</p>
            <div className="toolbar">
              <span className="badge">{report.trimmed_names} names trimmed</span>
              <span className="badge">{report.power_mapped} power mapped</span>
              <span className="badge">{report.rx_only_locked} RX locks</span>
              <span className={report.out_of_band ? "badge bad" : "badge ok"}>{report.out_of_band} out of band</span>
            </div>
            <ul>
              {report.channels.flatMap((row) => row.notes).slice(0, 12).map((note, index) => (
                <li key={`${note.slot}-${note.code}-${index}`}>{note.message}</li>
              ))}
            </ul>
          </>
        ) : <p className="muted">Building the conversion…</p>}
        <div className="modal-actions">
          <button className="btn" type="button" onClick={() => deck.openModal(null)}>Cancel</button>
          <button
            className="btn primary"
            type="button"
            disabled={!report}
            onClick={() => {
              if (!report) return;
              deck.applyPorted(report.target_radio_id, report.channels.map((row) => row.channel), report.summary);
            }}
          >
            Use this lineup
          </button>
        </div>
      </div>
    </div>
  );
}

function BackupDrawer() {
  const deck = useDeck();
  const [location, setLocation] = useState<BackupLocation | null>(null);
  const [draft, setDraft] = useState("");

  useEffect(() => {
    let cancel = false;
    api.backupLocation()
      .then((info) => {
        if (cancel) return;
        setLocation(info);
        setDraft(info.path);
      })
      .catch((err: unknown) => deck.notify(textOf(err)));
    return () => {
      cancel = true;
    };
  }, []);

  function applyLocation(info: BackupLocation, note: string) {
    setLocation(info);
    setDraft(info.path);
    void deck.refreshBackups();
    deck.notify(note);
  }

  return (
    <div className="overlay drawer-wrap" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) deck.openModal(null); }}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-labelledby="backup-title">
        <h2 id="backup-title">Backups</h2>
        <p className="muted">Every download and upload stores a timestamped snapshot. Restore puts that lineup back in the editor.</p>
        <div className="setting">
          <span className="label">Backup folder</span>
          <p className="mono path-text" aria-label="Active backup folder">{location?.path || "Loading…"}</p>
          <label className="field">
            <span>Save location</span>
            <input
              aria-label="Backup folder path"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="Paste a folder path"
            />
          </label>
          <div className="toolbar">
            <button
              className="btn small primary"
              type="button"
              onClick={() => {
                void api.saveBackupLocation(draft)
                  .then((info) => applyLocation(info, "Backup folder updated."))
                  .catch((err: unknown) => deck.notify(textOf(err)));
              }}
            >
              Save
            </button>
            <button
              className="btn small"
              type="button"
              onClick={() => {
                void api.browseBackupFolder()
                  .then(async (picked) => {
                    if (picked.cancelled || !picked.path) {
                      deck.notify(picked.message || "Folder selection was cancelled.");
                      return;
                    }
                    const info = await api.saveBackupLocation(picked.path);
                    applyLocation(info, "Backup folder updated.");
                  })
                  .catch((err: unknown) => deck.notify(textOf(err)));
              }}
            >
              Browse…
            </button>
            <button
              className="btn small"
              type="button"
              onClick={() => {
                void api.resetBackupLocation()
                  .then((info) => applyLocation(info, "Backup folder reset to the default."))
                  .catch((err: unknown) => deck.notify(textOf(err)));
              }}
            >
              Reset to default
            </button>
            <button
              className="btn small"
              type="button"
              onClick={() => {
                void api.openBackupFolder()
                  .then((result) => deck.notify(`Opened ${result.path}`))
                  .catch((err: unknown) => deck.notify(textOf(err)));
              }}
            >
              Open backup folder
            </button>
          </div>
        </div>
        <button className="btn primary" type="button" onClick={() => void deck.backupNow()}>Backup now</button>
        <div className="list" style={{ marginTop: 12 }}>
          {deck.backups.map((backup) => (
            <div className="list-row" key={backup.id}>
              <div>
                <strong>{backup.kind}</strong>
                <div className="muted">{backup.radio_label} · {backup.channel_count} ch · {backup.created_at.replace("T", " ").replace("+00:00", "Z")}</div>
                <div className="muted">{backup.note}</div>
              </div>
              <div className="toolbar">
                <button className="btn small" type="button" onClick={() => void deck.restoreBackup(backup.id)}>Restore</button>
                <a className="btn small" href={`/api/backups/${encodeURIComponent(backup.id)}/file?kind=csv`}>CSV</a>
                <button className="btn small danger" type="button" onClick={() => void deck.deleteBackup(backup.id)}>Delete</button>
              </div>
            </div>
          ))}
          {!deck.backups.length ? <p>No backups yet. Download from the radio or choose Backup now.</p> : null}
        </div>
        <div className="modal-actions">
          <button className="btn" type="button" onClick={() => deck.openModal(null)}>Close</button>
        </div>
      </aside>
    </div>
  );
}
