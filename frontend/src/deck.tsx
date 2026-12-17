import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import * as api from "./api";
import { blankChannel, suggestOffset } from "./format";
import type {
  BackupSummary,
  Channel,
  DriverSetting,
  EngineStatus,
  Issue,
  LegendItem,
  ModalId,
  PortInfo,
  ProfileRecord,
  RadioProfile,
  RadioProgress,
  ServiceOption,
  SessionData,
  SettingGroup,
  TutorialStep,
  ViewId,
} from "./types";

interface Deck {
  ready: boolean;
  error: string;
  version: string;
  engine: EngineStatus | null;
  radios: RadioProfile[];
  radio: RadioProfile | null;
  radioId: string;
  port: string;
  portManual: boolean;
  ports: PortInfo[];
  channels: Channel[];
  settings: Record<string, string>;
  driverSettings: DriverSetting[];
  schema: SettingGroup[];
  profiles: ProfileRecord[];
  backups: BackupSummary[];
  tutorial: TutorialStep[];
  tips: Record<string, string>;
  legend: LegendItem[];
  services: ServiceOption[];
  tones: number[];
  issues: Issue[];
  readyToFlash: boolean;
  view: ViewId;
  theme: "dark" | "light";
  tutorialOpen: boolean;
  tutorialStep: number;
  banner: string;
  modal: ModalId;
  filter: string;
  selected: number[];
  setView: (view: ViewId) => void;
  setRadioId: (id: string) => void;
  setPort: (port: string) => void;
  detectCable: () => void;
  setFilter: (filter: string) => void;
  setTheme: (theme: "dark" | "light") => void;
  setTutorialOpen: (open: boolean) => void;
  setTutorialStep: (step: number) => void;
  dismissBanner: () => void;
  notify: (message: string) => void;
  openModal: (modal: ModalId) => void;
  patchChannel: (slot: number, partial: Partial<Channel>) => void;
  setSetting: (key: string, value: string) => void;
  setDriverValue: (key: string, value: string) => void;
  removeChannel: (slot: number) => void;
  addBlank: () => Promise<void>;
  addPrepared: (channel: Channel) => Promise<void>;
  reorder: (fromSlot: number, toSlot: number) => void;
  toggleSelected: (slot: number) => void;
  setSelected: (slots: number[]) => void;
  bulk: (partial: Partial<Channel>) => void;
  runCleanup: (flags: { remove_duplicates?: boolean; compact?: boolean; trim_names?: boolean }) => Promise<void>;
  runGuardrails: () => Promise<void>;
  downloadRadio: () => Promise<void>;
  uploadRadio: () => Promise<void>;
  transferring: boolean;
  transfer: RadioProgress | null;
  importFile: (file: File) => Promise<void>;
  exportCsv: () => Promise<void>;
  exportImg: () => Promise<void>;
  saveProfile: (name: string, area: string) => Promise<void>;
  loadProfile: (id: string) => Promise<void>;
  mergeProfile: (id: string) => Promise<void>;
  deleteProfile: (id: string) => Promise<void>;
  backupNow: () => Promise<void>;
  refreshBackups: () => Promise<void>;
  restoreBackup: (id: string) => Promise<void>;
  deleteBackup: (id: string) => Promise<void>;
  refreshPorts: () => Promise<void>;
  applyPorted: (radioId: string, channels: Channel[], message: string) => void;
  reload: () => void;
}

const DeckContext = createContext<Deck | null>(null);

export function useDeck(): Deck {
  const value = useContext(DeckContext);
  if (!value) throw new Error("ChirpDeck is still starting.");
  return value;
}

function textOf(err: unknown): string {
  if (err instanceof DOMException && err.name === "AbortError") return "";
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}

export function DeckProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [version, setVersion] = useState("0.10.0");
  const [engine, setEngine] = useState<EngineStatus | null>(null);
  const [radios, setRadios] = useState<RadioProfile[]>([]);
  const [radioId, setRadioId] = useState("baofeng-k6");
  const [port, setPortState] = useState("");
  const [portManual, setPortManual] = useState(false);
  const [ports, setPorts] = useState<PortInfo[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [settings, setSettings] = useState<Record<string, string>>({});
  const [driverSettings, setDriverSettings] = useState<DriverSetting[]>([]);
  const [schema, setSchema] = useState<SettingGroup[]>([]);
  const [profiles, setProfiles] = useState<ProfileRecord[]>([]);
  const [backups, setBackups] = useState<BackupSummary[]>([]);
  const [tutorial, setTutorial] = useState<TutorialStep[]>([]);
  const [tips, setTips] = useState<Record<string, string>>({});
  const [legend, setLegend] = useState<LegendItem[]>([]);
  const [services, setServices] = useState<ServiceOption[]>([]);
  const [tones, setTones] = useState<number[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [readyToFlash, setReadyToFlash] = useState(true);
  const [view, setView] = useState<ViewId>("lineup");
  const [theme, setThemeState] = useState<"dark" | "light">(() => (localStorage.getItem("chirpdeck-theme") === "light" ? "light" : "dark"));
  const [tutorialOpen, setTutorialOpenState] = useState(() => localStorage.getItem("chirpdeck-tutorial") !== "0");
  const [tutorialStep, setTutorialStep] = useState(0);
  const [banner, setBanner] = useState("");
  const [modal, setModal] = useState<ModalId>(null);
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState<number[]>([]);
  const [boot, setBoot] = useState(0);
  const [transferring, setTransferring] = useState(false);
  const [transfer, setTransfer] = useState<RadioProgress | null>(null);
  const hydrated = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  const bannerTimer = useRef(0);
  const transferLock = useRef(false);

  const radio = radios.find((item) => item.id === radioId) ?? radios[0] ?? null;

  function notify(message: string) {
    if (!message) return;
    setBanner(message);
    window.clearTimeout(bannerTimer.current);
    bannerTimer.current = window.setTimeout(() => setBanner(""), 5000);
  }

  function applySession(session: SessionData) {
    setRadioId(session.radio_id);
    setPortState(session.port || "");
    setPortManual(Boolean(session.port_manual));
    setChannels(session.channels);
    setSettings(session.settings || {});
    setDriverSettings(session.driver_settings || []);
  }

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("chirpdeck-theme", theme);
  }, [theme]);

  useEffect(() => {
    let cancel = false;
    hydrated.current = false;
    api.bootstrap()
      .then((data) => {
        if (cancel) return;
        setVersion(data.version);
        setEngine(data.engine);
        setRadios(data.radios);
        applySession(data.session);
        setPorts(data.ports);
        setProfiles(data.profiles);
        setBackups(data.backups);
        setTutorial(data.tutorial);
        setTips(data.tips);
        setLegend(data.legend);
        setSchema(data.settings);
        setServices(data.services);
        setTones(data.tones);
        setError("");
        setReady(true);
        hydrated.current = true;
      })
      .catch((err: unknown) => {
        if (!cancel) setError(textOf(err) || "ChirpDeck could not start.");
      });
    return () => {
      cancel = true;
    };
  }, [boot]);

  useEffect(() => {
    if (!ready || !hydrated.current) return;
    const handle = window.setTimeout(() => {
      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      const payload: SessionData = {
        radio_id: radioId,
        port,
        port_manual: portManual,
        channels,
        settings,
        driver_settings: driverSettings,
        baseline_backup_id: null,
        baseline_image: null,
      };
      api.saveSession(payload, ctrl.signal).catch((err: unknown) => notify(textOf(err)));
    }, 400);
    return () => window.clearTimeout(handle);
  }, [ready, radioId, port, portManual, channels, settings, driverSettings]);

  useEffect(() => {
    if (!ready) return;
    const handle = window.setTimeout(() => {
      api.validate(radioId, channels)
        .then((result) => {
          setIssues(result.issues);
          setReadyToFlash(result.ready);
        })
        .catch(() => undefined);
    }, 250);
    return () => window.clearTimeout(handle);
  }, [ready, radioId, channels]);

  useEffect(() => {
    if (!ready) return;
    const snapshot = channels;
    const handle = window.setTimeout(() => {
      api.guardrails(radioId, snapshot)
        .then((result) => {
          const changed = result.channels.some((channel, index) => {
            const current = snapshot[index];
            return !current || channel.duplex !== current.duplex || channel.offset_mhz !== current.offset_mhz;
          });
          if (!changed) return;
          setChannels(result.channels);
          if (result.notes[0]) notify(result.notes[0]);
        })
        .catch(() => undefined);
    }, 450);
    return () => window.clearTimeout(handle);
  }, [ready, radioId, channels]);

  useEffect(() => {
    if (!ready) return;
    api.settingsSchema(radioId).then(setSchema).catch((err: unknown) => notify(textOf(err)));
  }, [ready, radioId]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setModal(null);
      const tag = document.activeElement?.tagName;
      if (event.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        const box = document.getElementById("channel-search");
        if (box) {
          event.preventDefault();
          box.focus();
        }
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function setPort(next: string) {
    setPortState(next);
    setPortManual(true);
  }

  const portRef = useRef(port);
  const manualRef = useRef(portManual);
  portRef.current = port;
  manualRef.current = portManual;
  const detectRef = useRef<(force: boolean) => Promise<void>>(async () => undefined);

  useEffect(() => {
    if (!ready) return;
    let cancel = false;

    async function run(force: boolean) {
      const focused = document.activeElement?.id === "cable-port";
      if (focused && !force) return;
      try {
        const result = await api.detectPort({
          port: portRef.current,
          manual: manualRef.current,
          force,
        });
        if (cancel) return;
        if (result.ports) setPorts(result.ports);
        if (result.switched && result.port !== portRef.current) {
          setPortManual(false);
          setPortState(result.port);
        }
        if ((result.switched || force) && result.message) notify(result.message);
      } catch (err: unknown) {
        if (force && !cancel) notify(textOf(err));
      }
    }

    detectRef.current = run;
    void run(false);
    const timer = window.setInterval(() => void run(false), 4000);
    return () => {
      cancel = true;
      window.clearInterval(timer);
    };
  }, [ready]);

  function detectCable() {
    void detectRef.current(true);
  }

  function setTheme(next: "dark" | "light") {
    setThemeState(next);
  }

  function setTutorialOpen(open: boolean) {
    setTutorialOpenState(open);
    localStorage.setItem("chirpdeck-tutorial", open ? "1" : "0");
  }

  function patchChannel(slot: number, partial: Partial<Channel>) {
    setChannels((prev) => prev.map((channel) => {
      if (channel.slot !== slot) return channel;
      const next = { ...channel, ...partial };
      if ((partial.duplex === "+" || partial.duplex === "-") && !next.offset_mhz) {
        next.offset_mhz = suggestOffset(next.freq_mhz);
      }
      if (partial.duplex === "off") next.offset_mhz = 0;
      return next;
    }));
  }

  function setSetting(key: string, value: string) {
    setSettings((prev) => ({ ...prev, [key]: value }));
  }

  function setDriverValue(key: string, value: string) {
    setDriverSettings((prev) => prev.map((item) => (item.key === key ? { ...item, value } : item)));
  }

  function removeChannel(slot: number) {
    setChannels((prev) => prev.filter((channel) => channel.slot !== slot));
    setSelected((prev) => prev.filter((item) => item !== slot));
  }

  async function addBlank() {
    if (!radio) return;
    try {
      const channel = await api.prepare(radio.id, blankChannel(0, radio.modes[0] || "FM", radio.power_levels[0] || "High"), channels);
      setChannels((prev) => [...prev, channel]);
      notify(`Added an empty memory at slot ${channel.slot}.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function addPrepared(channel: Channel) {
    if (!radio) return;
    const same = channels.some((item) => Math.abs(item.freq_mhz - channel.freq_mhz) < 0.0001 && item.duplex === channel.duplex);
    if (same) {
      notify(`${channel.name || formatName(channel)} is already in the lineup.`);
      return;
    }
    try {
      const prepared = await api.prepare(radio.id, { ...channel, slot: 0 }, channels);
      setChannels((prev) => [...prev, prepared]);
      const locked = prepared.duplex === "off" ? " Transmit is locked off." : "";
      notify(`Added ${prepared.name || "channel"} on slot ${prepared.slot}.${locked}`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  function reorder(fromSlot: number, toSlot: number) {
    setChannels((prev) => {
      const items = [...prev].sort((a, b) => a.slot - b.slot);
      const from = items.findIndex((item) => item.slot === fromSlot);
      const to = items.findIndex((item) => item.slot === toSlot);
      if (from < 0 || to < 0 || from === to) return prev;
      const [moved] = items.splice(from, 1);
      items.splice(to, 0, moved);
      const slots = prev.map((item) => item.slot).sort((a, b) => a - b);
      return items.map((item, index) => ({ ...item, slot: slots[index] }));
    });
  }

  function toggleSelected(slot: number) {
    setSelected((prev) => (prev.includes(slot) ? prev.filter((item) => item !== slot) : [...prev, slot]));
  }

  function bulk(partial: Partial<Channel>) {
    const chosen = new Set(selected);
    setChannels((prev) => prev.map((channel) => (chosen.has(channel.slot) ? { ...channel, ...partial } : channel)));
  }

  async function runCleanup(flags: { remove_duplicates?: boolean; compact?: boolean; trim_names?: boolean }) {
    try {
      const report = await api.cleanup(radioId, channels, flags);
      setChannels(report.channels);
      notify(report.notes.length ? report.notes.join(" ") : "Nothing needed cleanup.");
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function runGuardrails() {
    try {
      const report = await api.guardrails(radioId, channels);
      setChannels(report.channels);
      notify(report.notes.length ? report.notes.join(" ") : "Listen-only channels already have transmit locked off.");
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function refreshBackups() {
    setBackups(await api.backups());
  }

  async function trackTransfer(operation: "download" | "upload", work: () => Promise<void>) {
    if (transferLock.current) return;
    transferLock.current = true;
    setTransferring(true);
    setTransfer({
      active: true,
      operation,
      percent: null,
      cur: null,
      max: null,
      stage: `Connecting to ${port || "the radio"}…`,
      message: `Connecting to ${port || "the radio"}…`,
      elapsed_ms: 0,
      error: null,
    });
    const startedAt = Date.now();
    let stop = false;
    const timer = window.setInterval(() => {
      const localElapsed = Date.now() - startedAt;
      void api.radioProgress()
        .then((snap) => {
          if (stop) return;
          const elapsed_ms = Math.max(snap.elapsed_ms || 0, localElapsed);
          if (snap.active) {
            setTransfer({ ...snap, elapsed_ms });
            return;
          }
          setTransfer((prev) => (prev ? { ...prev, elapsed_ms } : prev));
        })
        .catch(() => {
          if (stop) return;
          setTransfer((prev) => (prev ? { ...prev, elapsed_ms: Date.now() - startedAt } : prev));
        });
    }, 220);
    try {
      await work();
    } finally {
      stop = true;
      window.clearInterval(timer);
      transferLock.current = false;
      setTransferring(false);
      setTransfer(null);
    }
  }

  async function downloadRadio() {
    abortRef.current?.abort();
    try {
      await trackTransfer("download", async () => {
        const result = await api.radioDownload(radioId, port);
        if (result.channels) setChannels(result.channels);
        if (result.settings) setSettings(result.settings);
        if (result.driver_settings) setDriverSettings(result.driver_settings);
        await refreshBackups();
        notify(result.message);
      });
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function uploadRadio() {
    try {
      await trackTransfer("upload", async () => {
        const result = await api.radioUpload({
          radio_id: radioId,
          port,
          channels,
          settings,
          driver_settings: driverSettings,
          confirm: true,
        });
        await refreshBackups();
        setModal(null);
        notify(result.message);
      });
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function importFile(file: File) {
    abortRef.current?.abort();
    try {
      const result = await api.importFile(file);
      applySession(result.session);
      await refreshBackups();
      notify(result.loaded.message || `Imported ${result.loaded.channels.length} channel(s) from ${file.name}.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function exportCsv() {
    try {
      const saved = await api.downloadPost("/api/files/export.csv", { radio_id: radioId, channels }, "chirpdeck.csv");
      notify(`Saved ${saved.name}. This CSV opens in upstream CHIRP.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function exportImg() {
    try {
      const saved = await api.downloadPost("/api/files/export.img", { radio_id: radioId, channels, settings }, "chirpdeck.img");
      notify(saved.source === "chirp"
        ? `Saved ${saved.name} from the live CHIRP driver.`
        : `Saved ${saved.name}. ChirpDeck can reopen it. A binary radio image is written when the live CHIRP driver is loaded.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function saveProfile(name: string, area: string) {
    try {
      const profile = await api.saveProfile({ name, radio_id: radioId, channels, area });
      setProfiles((prev) => [...prev.filter((item) => item.id !== profile.id), profile]);
      notify(`Saved travel profile “${profile.name}”.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function loadProfile(id: string) {
    try {
      const result = await api.loadProfile(id);
      setChannels(result.channels);
      if (radios.some((item) => item.id === result.profile.radio_id)) setRadioId(result.profile.radio_id);
      setView("lineup");
      notify(`Loaded “${result.profile.name}”.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function mergeProfile(id: string) {
    try {
      const result = await api.mergeProfile(id, radioId, channels);
      setChannels(result.channels);
      notify(result.added
        ? `Merged ${result.added} channel(s) from “${result.profile.name}”.`
        : `“${result.profile.name}” is already in this lineup.`);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function deleteProfile(id: string) {
    try {
      await api.deleteProfile(id);
      setProfiles((prev) => prev.filter((item) => item.id !== id));
      notify("Profile deleted.");
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function backupNow() {
    try {
      const summary = await api.manualBackup(radioId, channels, settings);
      setBackups((prev) => [summary, ...prev.filter((item) => item.id !== summary.id)]);
      notify("Manual backup saved.");
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function restoreBackup(id: string) {
    abortRef.current?.abort();
    try {
      const result = await api.restoreBackup(id);
      applySession(result.session);
      setView("lineup");
      setModal(null);
      notify(result.message);
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function deleteBackup(id: string) {
    try {
      await api.deleteBackup(id);
      setBackups((prev) => prev.filter((item) => item.id !== id));
    } catch (err) {
      notify(textOf(err));
    }
  }

  async function refreshPorts() {
    try {
      const result = await api.ports();
      setPorts(result.ports);
    } catch (err) {
      notify(textOf(err));
    }
  }

  function applyPorted(nextRadio: string, nextChannels: Channel[], message: string) {
    setRadioId(nextRadio);
    setChannels(nextChannels);
    setView("lineup");
    setModal(null);
    notify(message);
  }

  const value: Deck = {
    ready,
    error,
    version,
    engine,
    radios,
    radio,
    radioId,
    port,
    portManual,
    ports,
    channels,
    settings,
    driverSettings,
    schema,
    profiles,
    backups,
    tutorial,
    tips,
    legend,
    services,
    tones,
    issues,
    readyToFlash,
    view,
    theme,
    tutorialOpen,
    tutorialStep,
    banner,
    modal,
    filter,
    selected,
    setView,
    setRadioId,
    setPort,
    detectCable,
    setFilter,
    setTheme,
    setTutorialOpen,
    setTutorialStep,
    dismissBanner: () => setBanner(""),
    notify,
    openModal: setModal,
    patchChannel,
    setSetting,
    setDriverValue,
    removeChannel,
    addBlank,
    addPrepared,
    reorder,
    toggleSelected,
    setSelected,
    bulk,
    runCleanup,
    runGuardrails,
    downloadRadio,
    uploadRadio,
    transferring,
    transfer,
    importFile,
    exportCsv,
    exportImg,
    saveProfile,
    loadProfile,
    mergeProfile,
    deleteProfile,
    backupNow,
    refreshBackups,
    restoreBackup,
    deleteBackup,
    refreshPorts,
    applyPorted,
    reload: () => setBoot((item) => item + 1),
  };

  return <DeckContext.Provider value={value}>{children}</DeckContext.Provider>;
}

function formatName(channel: Channel): string {
  return channel.name || `${channel.freq_mhz} MHz`;
}
