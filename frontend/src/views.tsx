import { useEffect, useMemo, useRef, useState } from "react";
import * as api from "./api";
import { useDeck } from "./deck";
import { categoryFor, categoryLabel, directoryLabel, duplexLabel, formatMHz, offsetLabel, slotSpan, toneLabel } from "./format";
import { ServiceIcon } from "./icons";
import type { Channel, CheatsheetSource, FinderEntry, Issue } from "./types";

export function Tip({ label, text }: { label: string; text?: string }) {
  return (
    <span className="tip" tabIndex={0}>
      {label}
      {text ? <span className="tip-bubble" role="tooltip">{text}</span> : null}
    </span>
  );
}

function MHzField({
  value,
  label,
  disabled,
  onCommit,
}: {
  value: number;
  label: string;
  disabled?: boolean;
  onCommit: (next: number) => void;
}) {
  const [text, setText] = useState(formatMHz(value));
  useEffect(() => {
    setText(formatMHz(value));
  }, [value]);
  return (
    <input
      className="mhz"
      aria-label={label}
      inputMode="decimal"
      disabled={disabled}
      value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={() => {
        const parsed = Number(text);
        if (Number.isFinite(parsed)) onCommit(parsed);
        else setText(formatMHz(value));
      }}
      onKeyDown={(event) => {
        if (event.key === "Enter") (event.target as HTMLInputElement).blur();
      }}
    />
  );
}

function issuesFor(issues: Issue[], slot: number): Issue[] {
  return issues.filter((issue) => issue.slot === slot);
}

export function CapabilityBar() {
  const { radio, engine, issues, readyToFlash, channels } = useDeck();
  if (!radio) return null;
  const errors = issues.filter((issue) => issue.level === "error").length;
  const warnings = issues.filter((issue) => issue.level === "warning").length;
  return (
    <section className="cap" aria-label="Radio capabilities">
      <div className="cap-grid">
        <div>
          <span>Transmit</span>
          <strong>{radio.tx_bands.map((band) => band.label).join(", ") || "None"}</strong>
          <span>{radio.tx_bands.map((band) => `${band.min_mhz}–${band.max_mhz}`).join(" · ")}</span>
        </div>
        <div>
          <span>Receive only</span>
          <strong>{radio.rx_only_bands.map((band) => band.label).join(", ") || "None"}</strong>
          <span>{radio.rx_only_bands.map((band) => `${band.min_mhz}–${band.max_mhz}`).join(" · ") || "No extra listen-only span"}</span>
        </div>
        <div>
          <span>Memories</span>
          <strong>{slotSpan(radio.memory_bounds)}</strong>
          <span>{channels.length} programmed · names up to {radio.max_name_len}</span>
        </div>
        <div>
          <span>Modes / power</span>
          <strong>{radio.modes.join(" · ")}</strong>
          <span>{radio.power_levels.join(" / ")} · {radio.charset === "upper" ? "Uppercase names" : "ASCII names"}</span>
        </div>
      </div>
      <p className="engine-detail">
        {readyToFlash ? "Every channel passes this radio's checks." : `${errors} error${errors === 1 ? "" : "s"} block flashing.`}
        {warnings ? ` ${warnings} warning${warnings === 1 ? "" : "s"}.` : ""}
        {" "}
        {engine?.mode === "chirp"
          ? `Live CHIRP${engine.chirp_version ? ` ${engine.chirp_version}` : ""} is reading this radio's real bands.`
          : "Offline engine: editing, CSV, backups, and the service tables work on this computer. A radio is written when CHIRP is installed."}
      </p>
    </section>
  );
}

export function Legend() {
  const { legend } = useDeck();
  return (
    <div className="legend" aria-label="Icon legend">
      {legend.map((item) => (
        <span className="legend-item" key={item.category} title={item.detail}>
          <ServiceIcon category={item.category} />
          {item.label}
        </span>
      ))}
    </div>
  );
}

export function Lineup() {
  const deck = useDeck();
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [tonePick, setTonePick] = useState("");
  const [powerPick, setPowerPick] = useState("");
  const ordered = useMemo(() => [...deck.channels].sort((a, b) => a.slot - b.slot), [deck.channels]);
  const visible = ordered.filter((channel) => matches(channel, deck.filter));
  const visibleSlots = visible.map((channel) => channel.slot);
  const allPicked = visibleSlots.length > 0 && visibleSlots.every((slot) => deck.selected.includes(slot));

  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Channel lineup</h2>
          <p>Search, edit in place, drag rows into order, then preview the upload.</p>
        </div>
        <span className={deck.readyToFlash ? "badge ok" : "badge bad"}>
          <span className="dot" />
          {deck.readyToFlash ? "Ready to flash" : "Fix errors first"}
        </span>
      </div>
      <CapabilityBar />
      <div className="toolbar">
        <input
          id="channel-search"
          className="search"
          placeholder="Filter name, frequency, service…  (/)"
          value={deck.filter}
          onChange={(event) => deck.setFilter(event.target.value)}
          aria-label="Filter channels"
        />
        <button className="btn small" type="button" onClick={() => void deck.addBlank()}>Add row</button>
        <button className="btn small" type="button" onClick={() => void deck.runGuardrails()}>Lock RX-only</button>
        <button className="btn small" type="button" onClick={() => void deck.runCleanup({ remove_duplicates: true })}>Drop duplicates</button>
        <button className="btn small" type="button" onClick={() => void deck.runCleanup({ compact: true })}>Compact slots</button>
        <button className="btn small" type="button" onClick={() => void deck.runCleanup({ trim_names: true })}>Trim names</button>
        <button className="btn small" type="button" onClick={() => deck.openModal("port")}>Port radio</button>
        <button className="btn small" type="button" onClick={() => fileRef.current?.click()}>Import</button>
        <button className="btn small" type="button" onClick={() => void deck.exportCsv()}>CSV</button>
        <button className="btn small" type="button" onClick={() => void deck.exportImg()}>IMG</button>
        <input
          ref={fileRef}
          hidden
          type="file"
          accept=".csv,.img,text/csv"
          aria-label="Import CHIRP CSV or image"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void deck.importFile(file);
          }}
        />
      </div>
      {deck.filter ? <p className="muted">Clear the filter to drag rows into a new order.</p> : null}
      {deck.selected.length ? (
        <div className="toolbar">
          <span className="muted">{deck.selected.length} selected</span>
          <select aria-label="Bulk tone" value={tonePick} onChange={(event) => setTonePick(event.target.value)}>
            <option value="">Set tone…</option>
            <option value="clear">None</option>
            {deck.tones.map((tone) => <option key={tone} value={String(tone)}>Tone {tone}</option>)}
          </select>
          <button
            className="btn small"
            type="button"
            disabled={!tonePick}
            onClick={() => {
              if (tonePick === "clear") deck.bulk({ tmode: "" });
              else deck.bulk({ tmode: "Tone", rtone: Number(tonePick), ctone: Number(tonePick) });
            }}
          >
            Apply tone
          </button>
          <select aria-label="Bulk power" value={powerPick} onChange={(event) => setPowerPick(event.target.value)}>
            <option value="">Set power…</option>
            {(deck.radio?.power_levels || []).map((level) => <option key={level} value={level}>{level}</option>)}
          </select>
          <button className="btn small" type="button" disabled={!powerPick} onClick={() => deck.bulk({ power: powerPick })}>Apply power</button>
        </div>
      ) : null}
      <Legend />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>
                <input
                  type="checkbox"
                  aria-label="Select visible channels"
                  checked={allPicked}
                  onChange={(event) => {
                    if (event.target.checked) {
                      deck.setSelected(Array.from(new Set([...deck.selected, ...visibleSlots])));
                    } else {
                      deck.setSelected(deck.selected.filter((slot) => !visibleSlots.includes(slot)));
                    }
                  }}
                />
              </th>
              <th />
              <th><Tip label="Slot" text={deck.tips.slot} /></th>
              <th><Tip label="Name" text={deck.tips.name} /></th>
              <th><Tip label="Frequency" text={deck.tips.frequency} /></th>
              <th><Tip label="Duplex" text={deck.tips.duplex} /></th>
              <th><Tip label="Offset" text={deck.tips.offset} /></th>
              <th><Tip label="Tone" text={deck.tips.tone} /></th>
              <th><Tip label="Mode" text={deck.tips.mode} /></th>
              <th><Tip label="Power" text={deck.tips.power} /></th>
              <th><Tip label="RX Only" text={deck.tips.rx_only} /></th>
              <th />
            </tr>
          </thead>
          <tbody>
            {visible.map((channel, index) => (
              <ChannelRow key={`${channel.slot}-${index}-${channel.freq_mhz}`} channel={channel} dragEnabled={!deck.filter} />
            ))}
            {!visible.length ? (
              <tr>
                <td colSpan={12}>No channels match this filter.</td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function matches(channel: Channel, query: string): boolean {
  const needle = query.trim().toLowerCase();
  if (!needle) return true;
  const haystack = [
    channel.name,
    String(channel.slot),
    formatMHz(channel.freq_mhz),
    channel.mode,
    channel.power,
    channel.comment,
    categoryLabel(categoryFor(channel.freq_mhz, channel.mode)),
    duplexLabel(channel.duplex),
    toneLabel(channel),
  ].join(" ").toLowerCase();
  return haystack.includes(needle);
}

function ChannelRow({ channel, dragEnabled }: { channel: Channel; dragEnabled: boolean }) {
  const deck = useDeck();
  const radio = deck.radio;
  const rowIssues = issuesFor(deck.issues, channel.slot);
  const level = rowIssues.some((issue) => issue.level === "error") ? "row-error" : rowIssues.length ? "row-warn" : "";
  const category = categoryFor(channel.freq_mhz, channel.mode);
  const duplexes = radio?.duplexes?.length ? radio.duplexes : ["", "+", "-", "off"];
  const modes = unique([...(radio?.modes || []), channel.mode]);
  const powers = unique([...(radio?.power_levels || []), channel.power]);
  const tmodes = unique([...(radio?.tmodes || []), channel.tmode || ""]);
  const toneValue = deck.tones.includes(channel.rtone) ? String(channel.rtone) : String(channel.rtone);

  return (
    <tr
      className={level}
      draggable={dragEnabled}
      onDragStart={(event) => {
        event.dataTransfer.setData("text/plain", String(channel.slot));
        event.dataTransfer.effectAllowed = "move";
      }}
      onDragOver={(event) => {
        if (dragEnabled) event.preventDefault();
      }}
      onDrop={(event) => {
        event.preventDefault();
        const from = Number(event.dataTransfer.getData("text/plain"));
        if (from) deck.reorder(from, channel.slot);
      }}
    >
      <td>
        <input
          type="checkbox"
          aria-label={`Select slot ${channel.slot}`}
          checked={deck.selected.includes(channel.slot)}
          onChange={() => deck.toggleSelected(channel.slot)}
        />
      </td>
      <td>{dragEnabled ? <span className="handle" title="Drag to reorder" aria-hidden="true">⋮⋮</span> : null}</td>
      <td className="slot">{channel.slot}</td>
      <td>
        <div className="name-cell">
          <ServiceIcon category={category} />
          <input
            aria-label={`Name for slot ${channel.slot}`}
            value={channel.name}
            maxLength={Math.max(radio?.max_name_len || 12, channel.name.length)}
            onChange={(event) => deck.patchChannel(channel.slot, { name: event.target.value })}
            onBlur={(event) => {
              if (radio?.charset === "upper") deck.patchChannel(channel.slot, { name: event.target.value.toUpperCase() });
            }}
          />
        </div>
      </td>
      <td>
        <MHzField
          label={`Frequency for slot ${channel.slot}`}
          value={channel.freq_mhz}
          onCommit={(freq) => deck.patchChannel(channel.slot, { freq_mhz: freq })}
        />
      </td>
      <td>
        <select
          aria-label={`Duplex for slot ${channel.slot}`}
          value={channel.duplex}
          onChange={(event) => deck.patchChannel(channel.slot, { duplex: event.target.value })}
        >
          {duplexes.map((item) => <option key={item || "simplex"} value={item}>{duplexLabel(item)}</option>)}
        </select>
      </td>
      <td>
        <MHzField
          label={`Offset for slot ${channel.slot}`}
          value={channel.offset_mhz}
          disabled={channel.duplex === "off" || channel.duplex === ""}
          onCommit={(offset) => deck.patchChannel(channel.slot, { offset_mhz: offset })}
        />
      </td>
      <td>
        <select
          aria-label={`Tone mode for slot ${channel.slot}`}
          value={channel.tmode}
          onChange={(event) => deck.patchChannel(channel.slot, { tmode: event.target.value })}
        >
          {tmodes.map((item) => <option key={item || "none"} value={item}>{item || "None"}</option>)}
        </select>
        {channel.tmode === "DTCS" || channel.tmode === "DTCS-R" ? (
          <input
            aria-label={`DCS code for slot ${channel.slot}`}
            type="number"
            value={channel.dtcs}
            onChange={(event) => deck.patchChannel(channel.slot, { dtcs: Number(event.target.value) })}
          />
        ) : (
          <select
            aria-label={`CTCSS tone for slot ${channel.slot}`}
            value={toneValue}
            disabled={!channel.tmode}
            onChange={(event) => deck.patchChannel(channel.slot, { rtone: Number(event.target.value), ctone: Number(event.target.value) })}
          >
            {!deck.tones.includes(channel.rtone) ? <option value={toneValue}>{channel.rtone}</option> : null}
            {deck.tones.map((tone) => <option key={tone} value={String(tone)}>{tone}</option>)}
          </select>
        )}
      </td>
      <td>
        <select
          aria-label={`Mode for slot ${channel.slot}`}
          value={channel.mode}
          onChange={(event) => deck.patchChannel(channel.slot, { mode: event.target.value })}
        >
          {modes.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      </td>
      <td>
        <select
          aria-label={`Power for slot ${channel.slot}`}
          value={channel.power}
          onChange={(event) => deck.patchChannel(channel.slot, { power: event.target.value })}
        >
          {powers.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      </td>
      <td className="status-cell">
        <div className="status-stack">
          {channel.duplex === "off" ? <span className="badge info">RX only</span> : <span className="badge ok">TX/RX</span>}
          {rowIssues.map((issue) => (
            <small key={`${issue.code}-${issue.message}`} className={issue.level === "error" ? "badge bad" : "badge warn"}>{issue.message}</small>
          ))}
        </div>
      </td>
      <td>
        <button className="btn small danger" type="button" onClick={() => deck.removeChannel(channel.slot)} aria-label={`Remove slot ${channel.slot}`}>
          Remove
        </button>
      </td>
    </tr>
  );
}

function unique(values: string[]): string[] {
  return Array.from(new Set(values.filter((value) => value !== undefined)));
}

export function FindView() {
  const deck = useDeck();
  const [query, setQuery] = useState("San Antonio, TX");
  const [service, setService] = useState("all");
  const [only, setOnly] = useState(true);
  const [nonce, setNonce] = useState(0);
  const [busy, setBusy] = useState(false);
  const [entries, setEntries] = useState<FinderEntry[]>([]);
  const [detail, setDetail] = useState("");
  const [status, setStatus] = useState("offline");
  const [place, setPlace] = useState<string | null>(null);

  useEffect(() => {
    let cancel = false;
    setBusy(true);
    api.searchFinder({ query, service, only_compatible: only, radio_id: deck.radioId })
      .then((found) => {
        if (cancel) return;
        setEntries(found.entries);
        setDetail(found.directory_detail);
        setStatus(found.directory_status);
        setPlace(found.place_label);
      })
      .catch((err: unknown) => {
        if (!cancel) deck.notify(err instanceof Error ? err.message : "Search failed.");
      })
      .finally(() => {
        if (!cancel) setBusy(false);
      });
    return () => {
      cancel = true;
    };
  }, [deck.radioId, service, only, nonce]);

  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Find frequencies</h2>
          <p>City, ZIP, or coordinates. NOAA, GMRS, FRS, MURS, calling, marine, and airband stay available offline.</p>
        </div>
      </div>
      <CapabilityBar />
      <div className="find-layout">
        <form
          className="card find-form"
          onSubmit={(event) => {
            event.preventDefault();
            setNonce((value) => value + 1);
          }}
        >
          <label className="field">
            <span>Place</span>
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Niceville, FL or 78254" aria-label="City, ZIP, or coordinates" />
          </label>
          <label className="field">
            <span>Service</span>
            <select value={service} onChange={(event) => setService(event.target.value)} aria-label="Service filter">
              {deck.services.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
            </select>
          </label>
          <label className="check">
            <input type="checkbox" checked={only} onChange={(event) => setOnly(event.target.checked)} />
            Only compatible with {deck.radio?.label || "this radio"}
          </label>
          <button className="btn primary" type="submit">{busy ? "Searching…" : "Search"}</button>
          <p className="muted">Try San Antonio, TX and Niceville, FL. Add fills duplex, offset, and tone, and locks weather and airband to receive.</p>
        </form>
        <div className="results">
          <div className="result-meta">
            <span className={status === "offline" ? "badge warn" : "badge ok"}>{directoryLabel(status)}</span>
            <span>{place ? place : "National tables"}</span>
            <span>{entries.length} shown</span>
          </div>
          <p className="muted">{detail}</p>
          <Legend />
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Service</th>
                  <th>Name</th>
                  <th>Frequency</th>
                  <th>Shift</th>
                  <th>Tone</th>
                  <th>Miles</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => {
                  const slotOnRadio = programmedSlot(entry.freq_mhz, deck.channels);
                  const already = slotOnRadio != null;
                  return (
                  <tr key={entry.id}>
                    <td><span className="name-cell"><ServiceIcon category={entry.category} />{categoryLabel(entry.category)}</span></td>
                    <td>
                      <div className="find-name">
                        <span>{entry.name}</span>
                        {slotOnRadio != null ? (
                          <span className="badge ok on-radio" aria-label={`Already on the radio in slot ${slotOnRadio}`}>
                            <svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true">
                              <path d="M20 6 9 17l-5-5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
                            </svg>
                            On radio · #{slotOnRadio}
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="freq">{formatMHz(entry.freq_mhz)}</td>
                    <td>{entry.rx_only ? "RX only" : offsetLabel({ duplex: entry.duplex, offset_mhz: entry.offset_mhz })}</td>
                    <td>{toneLabel({ tmode: entry.tmode, rtone: entry.rtone, ctone: entry.ctone, dtcs: entry.dtcs })}</td>
                    <td>{entry.distance_mi == null ? "—" : entry.distance_mi.toFixed(1)}</td>
                    <td>
                      <button
                        className="btn small primary"
                        type="button"
                        disabled={!entry.compatible || already}
                        title={already ? "Already in the channel lineup" : entry.compatible ? entry.notes : entry.compatibility}
                        onClick={() => void deck.addPrepared({
                          slot: 0,
                          name: entry.name,
                          freq_mhz: entry.freq_mhz,
                          duplex: entry.rx_only ? "off" : entry.duplex,
                          offset_mhz: entry.rx_only ? 0 : entry.offset_mhz,
                          tmode: entry.tmode,
                          rtone: entry.rtone,
                          ctone: entry.ctone,
                          dtcs: entry.dtcs,
                          dtcs_polarity: "NN",
                          rx_dtcs: 23,
                          cross_mode: "Tone->Tone",
                          mode: entry.mode,
                          power: entry.rx_only ? "Low" : "High",
                          skip: "",
                          comment: entry.notes,
                          tuning_step: entry.mode === "AM" ? 25 : 5,
                        })}
                      >
                        {already ? "In lineup" : "Add"}
                      </button>
                    </td>
                  </tr>
                  );
                })}
                {!entries.length ? <tr><td colSpan={7}>{busy ? "Looking up frequencies…" : "Nothing matched. Widen the service filter or turn off the compatibility limit."}</td></tr> : null}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

export function SettingsView() {
  const deck = useDeck();
  const groups = new Map<string, typeof deck.driverSettings>();
  for (const item of deck.driverSettings) {
    const bucket = groups.get(item.group) || [];
    bucket.push(item);
    groups.set(item.group, bucket);
  }
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Radio settings</h2>
          <p>The menus people actually look for, in plain language. These travel with the backup and the flash.</p>
        </div>
      </div>
      <div className="cards">
        {deck.schema.map((group) => (
          <article className="card" key={group.id}>
            <h3>{group.title}</h3>
            <p className="desc">{group.description}</p>
            {group.settings.map((field) => {
              const value = deck.settings[field.key] ?? field.value ?? field.default;
              return (
                <div className="setting" key={field.key}>
                  {field.type === "bool" ? (
                    <label className="check">
                      <input type="checkbox" checked={value === "true"} onChange={(event) => deck.setSetting(field.key, event.target.checked ? "true" : "false")} />
                      <strong>{field.label}</strong>
                    </label>
                  ) : (
                    <label className="field">
                      <span>{field.label}</span>
                      {field.type === "choice" ? (
                        <select value={value} onChange={(event) => deck.setSetting(field.key, event.target.value)}>
                          {field.choices.map((choice) => <option key={choice} value={choice}>{choice}</option>)}
                          {!field.choices.includes(value) && value ? <option value={value}>{value}</option> : null}
                        </select>
                      ) : (
                        <input
                          type={field.type === "int" ? "number" : "text"}
                          min={field.min ?? undefined}
                          max={field.max ?? undefined}
                          value={value}
                          onChange={(event) => deck.setSetting(field.key, event.target.value)}
                        />
                      )}
                    </label>
                  )}
                  <p>{field.description}</p>
                </div>
              );
            })}
          </article>
        ))}
        {Array.from(groups.entries()).map(([name, fields]) => (
          <article className="card" key={name}>
            <h3>{name}</h3>
            <p className="desc">Fields read from the live CHIRP driver on the last download.</p>
            {fields.map((field) => (
              <label className="field setting" key={field.key}>
                <span>{field.label}</span>
                <input value={field.value} onChange={(event) => deck.setDriverValue(field.key, event.target.value)} />
                {field.description ? <p>{field.description}</p> : null}
              </label>
            ))}
          </article>
        ))}
      </div>
    </section>
  );
}

export function ProfilesView() {
  const deck = useDeck();
  const [name, setName] = useState("");
  const [area, setArea] = useState("");
  return (
    <section>
      <div className="page-head">
        <div>
          <h2>Travel profiles</h2>
          <p>Save a city pack, load it as the whole lineup, or merge it into the channels already on the radio.</p>
        </div>
      </div>
      <form
        className="card"
        style={{ marginBottom: 12 }}
        onSubmit={(event) => {
          event.preventDefault();
          if (!name.trim()) {
            deck.notify("Name the profile before saving it.");
            return;
          }
          void deck.saveProfile(name.trim(), area.trim());
          setName("");
          setArea("");
        }}
      >
        <div className="toolbar">
          <label className="field grow">
            <span>Profile name</span>
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="San Antonio Home" />
          </label>
          <label className="field">
            <span>Area</span>
            <input value={area} onChange={(event) => setArea(event.target.value)} placeholder="san-antonio" />
          </label>
          <button className="btn primary" type="submit">Save current lineup</button>
        </div>
      </form>
      <div className="cards">
        {deck.profiles.map((profile) => (
          <article className="card" key={profile.id}>
            <h3>{profile.name}</h3>
            <p className="desc">{profile.channels.length} channels{profile.area ? ` · ${profile.area}` : ""} · {profile.radio_id}</p>
            <div className="toolbar">
              <button className="btn small primary" type="button" onClick={() => void deck.loadProfile(profile.id)}>Load</button>
              <button className="btn small" type="button" onClick={() => void deck.mergeProfile(profile.id)}>Merge</button>
              <button
                className="btn small danger"
                type="button"
                onClick={() => {
                  if (window.confirm(`Delete “${profile.name}”?`)) void deck.deleteProfile(profile.id);
                }}
              >
                Delete
              </button>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

const ON_RADIO_MHZ = 0.0005;

function programmedSlot(freq: number, channels: Channel[]): number | null {
  let slot: number | null = null;
  for (const channel of channels) {
    if (Math.abs(channel.freq_mhz - freq) <= ON_RADIO_MHZ && (slot == null || channel.slot < slot)) {
      slot = channel.slot;
    }
  }
  return slot;
}

export function CheatView() {
  const deck = useDeck();
  const [sheet, setSheet] = useState<CheatsheetSource | null>(null);
  useEffect(() => {
    let cancel = false;
    api.cheatsheetSource(deck.radioId, deck.channels)
      .then((source) => {
        if (!cancel) setSheet(source);
      })
      .catch(() => {
        if (!cancel) {
          setSheet({
            channels: deck.channels,
            caption: "No radio backup yet — showing current working lineup",
            backup: null,
          });
        }
      });
    return () => {
      cancel = true;
    };
  }, [deck.radioId, deck.channels, deck.backups]);
  const ordered = [...(sheet?.channels || [])].sort((a, b) => a.slot - b.slot);
  const caption = sheet?.caption || "";
  return (
    <section>
      <div className="page-head no-print">
        <div>
          <h2>Pocket cheat sheet</h2>
          <p>A phone-sized card for the glove box. Print uses the browser’s Save as PDF.</p>
        </div>
        <div className="toolbar">
          <button className="btn" type="button" onClick={() => window.print()}>Print / PDF</button>
          <button
            className="btn primary"
            type="button"
            onClick={() => {
              void api.downloadPost("/api/cheatsheet", { radio_id: deck.radioId, channels: deck.channels }, "chirpdeck-cheatsheet.html")
                .then((saved) => deck.notify(`Saved ${saved.name}.`))
                .catch((err: unknown) => deck.notify(err instanceof Error ? err.message : "Could not save the cheat sheet."));
            }}
          >
            Save HTML
          </button>
        </div>
      </div>
      <div id="cheat-sheet">
        <p className="muted">{deck.radio?.label} · {ordered.length} channels</p>
        {caption ? <p className="muted cheat-source">{caption}</p> : null}
        <div className="cheat-grid">
          {ordered.map((channel, index) => {
            const category = categoryFor(channel.freq_mhz, channel.mode);
            return (
              <article className="cheat-card" key={`${channel.slot}-${index}`}>
                <header>
                  <span className="name-cell"><ServiceIcon category={category} />{categoryLabel(category)}</span>
                  <span className="slot">#{channel.slot}</span>
                </header>
                <h3>{channel.name || "Unnamed"}</h3>
                <div className="freq">{formatMHz(channel.freq_mhz)} MHz</div>
                <p className="muted">{offsetLabel(channel)} · {toneLabel(channel)} · {channel.mode} · {channel.power}</p>
                {channel.duplex === "off" ? <span className="badge info">RX only</span> : <span className="badge ok">TX/RX</span>}
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
