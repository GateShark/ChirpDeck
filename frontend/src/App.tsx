import { DeckProvider, useDeck } from "./deck";
import { Mark } from "./icons";
import { Modals, TransferBar } from "./modals";
import { UpdateIndicator } from "./update";
import { CheatView, FindView, Lineup, ProfilesView, SettingsView } from "./views";
import type { ViewId } from "./types";

const NAV: Array<{ id: ViewId; label: string; hint: string }> = [
  { id: "lineup", label: "Channel lineup", hint: "Edit memories" },
  { id: "find", label: "Find frequencies", hint: "City, ZIP, services" },
  { id: "settings", label: "Radio settings", hint: "Plain-English menus" },
  { id: "profiles", label: "Travel profiles", hint: "Save and merge packs" },
  { id: "cheat", label: "Cheat sheet", hint: "Pocket reference" },
];

export default function App() {
  return (
    <DeckProvider>
      <Shell />
    </DeckProvider>
  );
}

function Shell() {
  const deck = useDeck();
  if (deck.error && !deck.ready) {
    return (
      <div className="fatal">
        <div>
          <h1>ChirpDeck did not start</h1>
          <p>{deck.error}</p>
          <button className="btn primary" type="button" onClick={deck.reload}>Try again</button>
        </div>
      </div>
    );
  }
  if (!deck.ready || !deck.engine) {
    return (
      <div className="loading">
        <div>
          <Mark />
          <h1>ChirpDeck</h1>
          <p className="muted">Reading the radio catalog…</p>
        </div>
      </div>
    );
  }

  const featured = [...deck.radios].sort((a, b) => Number(b.features_verified) - Number(a.features_verified) || a.label.localeCompare(b.label));
  const step = deck.tutorial[deck.tutorialStep];

  return (
    <div className="app">
      <header className="top no-print">
        <div className="brand">
          <Mark />
          <div>
            <h1>ChirpDeck</h1>
            <p>CHIRP programming, local to this computer</p>
          </div>
        </div>
        <div className="top-meta">
          <div title={deck.engine.detail}>
            <span className={deck.engine.mode === "chirp" ? "badge ok" : "badge warn"}>
              <span className="dot" />
              {deck.engine.label}
              {deck.engine.chirp_version ? ` · ${deck.engine.chirp_version}` : ""}
            </span>
          </div>
          <UpdateIndicator fallbackVersion={deck.version} />
        </div>
        <div className="top-controls">
          <label className="field">
            <span>Radio</span>
            <select aria-label="Active radio" value={deck.radioId} onChange={(event) => deck.setRadioId(event.target.value)}>
              {featured.map((radio) => (
                <option key={radio.id} value={radio.id}>
                  {radio.label}{radio.features_verified ? "" : " (driver)"}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Cable</span>
            <span className="port-row">
              <input
                id="cable-port"
                className="port-input"
                list="chirpdeck-ports"
                aria-label="Programming cable port"
                placeholder="COM7 / ttyUSB0"
                title="COM port or /dev/ttyUSB device"
                value={deck.port}
                onChange={(event) => deck.setPort(event.target.value)}
              />
              <button className="btn small" type="button" onClick={() => deck.detectCable()}>Auto-detect</button>
            </span>
            <datalist id="chirpdeck-ports">
              {deck.ports.map((item) => <option key={item.device} value={item.device}>{item.chipset}</option>)}
            </datalist>
          </label>
          <button className="btn" type="button" disabled={deck.transferring} onClick={() => void deck.downloadRadio()}>Download</button>
          <button className="btn primary" type="button" disabled={deck.transferring} onClick={() => deck.openModal("diff")}>Preview upload</button>
          <button className="btn warn" type="button" onClick={() => deck.openModal("cable")}>Test cable</button>
          <button className="btn ghost" type="button" onClick={() => deck.setTheme(deck.theme === "dark" ? "light" : "dark")}>
            {deck.theme === "dark" ? "Light" : "Dark"}
          </button>
          <button className="btn ghost" type="button" onClick={() => deck.setTutorialOpen(!deck.tutorialOpen)}>
            {deck.tutorialOpen ? "Hide tutorial" : "Guided tutorial"}
          </button>
        </div>
      </header>
      {deck.banner ? (
        <div className="banner no-print" role="status">
          <span>{deck.banner}</span>
          <button className="btn small ghost" type="button" onClick={deck.dismissBanner}>Dismiss</button>
        </div>
      ) : null}
      {deck.modal === "diff" ? null : <TransferBar />}
      <div className="shell">
        <nav className="side no-print" aria-label="Sections">
          {NAV.map((item) => (
            <button key={item.id} className={deck.view === item.id ? "nav-btn active" : "nav-btn"} type="button" onClick={() => deck.setView(item.id)}>
              {item.label}
              <small>{item.hint}</small>
            </button>
          ))}
          <button className="nav-btn" type="button" onClick={() => deck.openModal("backups")}>
            Backups
            <small>{deck.backups.length} saved</small>
          </button>
        </nav>
        <main>
          {deck.tutorialOpen && step ? (
            <section className="tutorial no-print" aria-label="Guided tutorial">
              <div className="steps">
                {deck.tutorial.map((item, index) => (
                  <button key={item.title} className={index === deck.tutorialStep ? "step-pip on" : "step-pip"} type="button" aria-label={item.title} onClick={() => deck.setTutorialStep(index)} />
                ))}
              </div>
              <h2>{step.title}</h2>
              <p>{step.body}</p>
              <p className="tip-line">{step.tip}</p>
              <div className="toolbar">
                <button className="btn small" type="button" disabled={deck.tutorialStep === 0} onClick={() => deck.setTutorialStep(deck.tutorialStep - 1)}>Back</button>
                <button
                  className="btn small primary"
                  type="button"
                  onClick={() => {
                    if (deck.tutorialStep >= deck.tutorial.length - 1) {
                      deck.setTutorialStep(0);
                      deck.setTutorialOpen(false);
                    } else {
                      deck.setTutorialStep(deck.tutorialStep + 1);
                    }
                  }}
                >
                  {deck.tutorialStep >= deck.tutorial.length - 1 ? "Done" : "Next"}
                </button>
              </div>
            </section>
          ) : null}
          {deck.view === "lineup" ? <Lineup /> : null}
          {deck.view === "find" ? <FindView /> : null}
          {deck.view === "settings" ? <SettingsView /> : null}
          {deck.view === "profiles" ? <ProfilesView /> : null}
          {deck.view === "cheat" ? <CheatView /> : null}
        </main>
      </div>
      <Modals />
    </div>
  );
}
