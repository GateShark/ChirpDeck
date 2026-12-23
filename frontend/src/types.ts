export interface Band {
  label: string;
  min_mhz: number;
  max_mhz: number;
}

export interface RadioProfile {
  id: string;
  label: string;
  vendor: string;
  model: string;
  variant: string;
  driver: string;
  chirp_id: string | null;
  memory_bounds: number[];
  max_name_len: number;
  tx_bands: Band[];
  rx_only_bands: Band[];
  modes: string[];
  power_levels: string[];
  duplexes: string[];
  tmodes: string[];
  charset: "upper" | "ascii";
  source: string;
  features_verified: boolean;
  notes: string;
}

export interface Channel {
  slot: number;
  name: string;
  freq_mhz: number;
  duplex: string;
  offset_mhz: number;
  tmode: string;
  rtone: number;
  ctone: number;
  dtcs: number;
  dtcs_polarity: string;
  rx_dtcs: number;
  cross_mode: string;
  mode: string;
  power: string;
  skip: string;
  comment: string;
  tuning_step: number;
}

export interface Issue {
  slot: number;
  level: "error" | "warning";
  code: string;
  message: string;
}

export interface PortNote {
  slot: number;
  name: string;
  code: string;
  message: string;
}

export interface PortedChannel {
  channel: Channel;
  fits: boolean;
  supported: boolean;
  rx_only: boolean;
  notes: PortNote[];
}

export interface PortReport {
  source_radio_id: string;
  target_radio_id: string;
  target_label: string;
  channels: PortedChannel[];
  summary: string;
  trimmed_names: number;
  power_mapped: number;
  out_of_band: number;
  rx_only_locked: number;
  mode_mapped: number;
  slots_moved: number;
  will_not_fit: number;
}

export interface FieldChange {
  field: string;
  label: string;
  before: string;
  after: string;
}

export interface ChannelChange {
  slot: number;
  name: string;
  changes: FieldChange[];
}

export interface DiffReport {
  added: Channel[];
  removed: Channel[];
  changed: ChannelChange[];
  settings_changed: FieldChange[];
  summary: string;
}

export interface FinderEntry {
  id: string;
  name: string;
  freq_mhz: number;
  duplex: string;
  offset_mhz: number;
  tmode: string;
  rtone: number;
  ctone: number;
  dtcs: number;
  mode: string;
  category: string;
  distance_mi: number | null;
  notes: string;
  source: string;
  compatible: boolean;
  rx_only: boolean;
  compatibility: string;
  lat: number | null;
  lon: number | null;
}

export interface FinderResponse {
  query: string;
  place_label: string | null;
  lat: number | null;
  lon: number | null;
  directory_status: string;
  directory_detail: string;
  entries: FinderEntry[];
  radio_id: string;
}

export interface DriverSetting {
  key: string;
  label: string;
  value: string;
  group: string;
  description: string;
}

export interface SessionData {
  radio_id: string;
  port: string;
  channels: Channel[];
  settings: Record<string, string>;
  driver_settings: DriverSetting[];
  baseline_backup_id: string | null;
  baseline_image: string | null;
  port_manual: boolean;
}

export interface BackupSummary {
  id: string;
  kind: string;
  created_at: string;
  radio_id: string;
  radio_label: string;
  port: string;
  channel_count: number;
  note: string;
  simulated: boolean;
  has_img: boolean;
  has_csv: boolean;
}

export interface ProfileRecord {
  id: string;
  name: string;
  radio_id: string;
  area: string;
  channels: Channel[];
  created_at: string;
  updated_at: string;
}

export interface EngineStatus {
  mode: "chirp" | "offline";
  label: string;
  chirp_version: string | null;
  chirp_path: string | null;
  detail: string;
  error: string | null;
  radio_count: number;
}

export interface ChecklistItem {
  id: string;
  label: string;
  detail: string;
  ok: boolean | null;
}

export interface BackupLocation {
  path: string;
  default_path: string;
  custom: boolean;
}

export interface PortDetectResult {
  port: string;
  switched: boolean;
  detected: string | null;
  chipset: string | null;
  message: string;
  ports: PortInfo[];
}

export interface PortInfo {
  device: string;
  description: string;
  hwid: string;
  vid: number | null;
  pid: number | null;
  manufacturer: string | null;
  chipset: string;
  likely_programming_cable: boolean;
  access: {
    checked: boolean;
    exists: boolean;
    readable: boolean;
    writable: boolean;
    ok: boolean;
    detail: string;
  };
}

export interface CableReport {
  platform: string;
  platform_label: string;
  engine_mode: string;
  selected_port: string | null;
  ports: PortInfo[];
  dialout: {
    applicable: boolean;
    ok: boolean;
    user: string;
    group: string | null;
    message: string;
    fix: string | null;
  };
  open_result: { ok?: boolean; opened?: boolean; detail?: string; message?: string } | null;
  chipsets_seen: string[];
  checklist: ChecklistItem[];
  summary: string;
}

export interface SettingField {
  key: string;
  label: string;
  type: "bool" | "int" | "choice" | "text";
  description: string;
  default: string;
  value: string;
  min: number | null;
  max: number | null;
  choices: string[];
  radios: string[];
}

export interface SettingGroup {
  id: string;
  title: string;
  description: string;
  settings: SettingField[];
}

export interface TutorialStep {
  title: string;
  body: string;
  tip: string;
}

export interface LegendItem {
  category: string;
  label: string;
  detail: string;
}

export interface ServiceOption {
  id: string;
  label: string;
}

export interface UpdateCommit {
  hash: string;
  short: string;
  message?: string;
}

export interface UpdateRelease {
  tag: string;
  version: string;
  name: string;
  html_url?: string;
  installer_url?: string;
}

export interface UpdateStatus {
  ok: boolean;
  state: string;
  version: string;
  current_commit: UpdateCommit | null;
  latest_commit: UpdateCommit | null;
  latest_release: UpdateRelease | null;
  update_available: boolean;
  commits_behind: number;
  incoming: Array<{ hash: string; short: string; message: string }>;
  local_changes: boolean;
  can_update: boolean;
  data_safe: boolean;
  message: string;
  cached: boolean;
  checked_at: string;
  install_kind?: string;
  download_url?: string | null;
}

export interface UpdateProgress {
  running: boolean;
  phase: string;
  label: string;
  log: string[];
  error: string | null;
  done: boolean;
  restarting: boolean;
  ok: boolean;
}

export interface ServerHealth {
  ok: boolean;
  version: string;
  engine: string;
  label: string;
  commit: string;
  pid: number;
}

export interface Bootstrap {
  version: string;
  engine: EngineStatus;
  radios: RadioProfile[];
  session: SessionData;
  ports: PortInfo[];
  profiles: ProfileRecord[];
  backups: BackupSummary[];
  tutorial: TutorialStep[];
  tips: Record<string, string>;
  legend: LegendItem[];
  settings: SettingGroup[];
  services: ServiceOption[];
  tones: number[];
}

export interface ValidateResult {
  issues: Issue[];
  ready: boolean;
}

export interface CleanupResult {
  channels: Channel[];
  removed_duplicates: number;
  trimmed_names: number;
  gaps_before: number[];
  gaps_after: number[];
  notes: string[];
}

export interface ClonePreview {
  diff: DiffReport;
  issues: Issue[];
  ready: boolean;
  has_baseline: boolean;
  simulated: boolean;
  message: string;
}

export interface CheatsheetSource {
  channels: Channel[];
  caption: string;
  backup: BackupSummary | null;
}

export interface CloneResult {
  simulated: boolean;
  read_from_radio?: boolean;
  flashed: boolean;
  needs_confirm?: boolean;
  message: string;
  backup?: BackupSummary;
  channels?: Channel[];
  settings?: Record<string, string>;
  driver_settings?: DriverSetting[];
  diff?: DiffReport;
}

export interface RadioProgress {
  active: boolean;
  operation: "download" | "upload" | null;
  percent: number | null;
  cur: number | null;
  max: number | null;
  stage: string;
  message: string;
  elapsed_ms: number;
  error: string | null;
}

export type ViewId = "lineup" | "find" | "settings" | "profiles" | "cheat";
export type ModalId = "cable" | "diff" | "port" | "backups" | null;
