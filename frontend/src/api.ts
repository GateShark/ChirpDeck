import type {
  BackupSummary,
  Bootstrap,
  CableReport,
  Channel,
  CheatsheetSource,
  CleanupResult,
  ClonePreview,
  CloneResult,
  EngineStatus,
  FinderResponse,
  BackupLocation,
  PortDetectResult,
  PortInfo,
  PortReport,
  ProfileRecord,
  RadioProfile,
  RadioProgress,
  ServerHealth,
  SessionData,
  SettingGroup,
  UpdateProgress,
  UpdateStatus,
  ValidateResult,
} from "./types";

export class ApiError extends Error {
  code: string;

  constructor(message: string, code = "error") {
    super(message);
    this.name = "ApiError";
    this.code = code;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    const detail = body.detail;
    if (typeof detail === "string") return new ApiError(detail);
    if (detail && typeof detail === "object" && !Array.isArray(detail) && "message" in detail) {
      return new ApiError(String(detail.message), String(detail.code || "error"));
    }
    if (Array.isArray(detail)) {
      const msg = detail.map((item) => (item && item.msg) || JSON.stringify(item)).join("; ");
      return new ApiError(msg || res.statusText);
    }
  } catch {
    /* response was not JSON */
  }
  return new ApiError(res.statusText || `Request failed (${res.status})`);
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError("ChirpDeck is not reachable. Start it with ./start-ubuntu.sh or start-windows.bat.");
  }
  if (!res.ok) throw await parseError(res);
  const type = res.headers.get("content-type") || "";
  if (type.includes("application/json")) return (await res.json()) as T;
  return undefined as T;
}

export function bootstrap(): Promise<Bootstrap> {
  return request("/api/bootstrap");
}

export function engine(): Promise<EngineStatus> {
  return request("/api/engine");
}

export function radios(): Promise<RadioProfile[]> {
  return request("/api/radios");
}

export function saveSession(session: SessionData, signal?: AbortSignal): Promise<SessionData> {
  return request("/api/session", { method: "PUT", body: JSON.stringify(session), signal });
}

export function validate(radioId: string, channels: Channel[]): Promise<ValidateResult> {
  return request("/api/channels/validate", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels }),
  });
}

export function guardrails(radioId: string, channels: Channel[]): Promise<{ channels: Channel[]; notes: string[] }> {
  return request("/api/channels/guardrails", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels }),
  });
}

export function cleanup(
  radioId: string,
  channels: Channel[],
  flags: { remove_duplicates?: boolean; compact?: boolean; trim_names?: boolean; apply_guardrails?: boolean },
): Promise<CleanupResult> {
  return request("/api/channels/cleanup", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels, ...flags }),
  });
}

export function port(channels: Channel[], sourceId: string, targetId: string): Promise<PortReport> {
  return request("/api/channels/port", {
    method: "POST",
    body: JSON.stringify({ channels, source_radio_id: sourceId, target_radio_id: targetId }),
  });
}

export function prepare(radioId: string, channel: Channel, channels: Channel[]): Promise<Channel> {
  return request<{ channel: Channel }>("/api/channels/prepare", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channel, channels }),
  }).then((body) => body.channel);
}

export function searchFinder(body: {
  query: string;
  service: string;
  only_compatible: boolean;
  radio_id: string;
}): Promise<FinderResponse> {
  return request("/api/finder/search", { method: "POST", body: JSON.stringify(body) });
}

export function ports(): Promise<{ ports: PortInfo[]; platform: string }> {
  return request("/api/ports");
}

export function detectPort(body: { port: string; manual: boolean; force?: boolean }): Promise<PortDetectResult> {
  return request("/api/ports/detect", { method: "POST", body: JSON.stringify(body) });
}

export function backupLocation(): Promise<BackupLocation> {
  return request("/api/backups/location");
}

export function saveBackupLocation(path: string): Promise<BackupLocation> {
  return request("/api/backups/location", { method: "PUT", body: JSON.stringify({ path }) });
}

export function resetBackupLocation(): Promise<BackupLocation> {
  return request("/api/backups/location/reset", { method: "POST" });
}

export function openBackupFolder(): Promise<{ opened: boolean; path: string }> {
  return request("/api/backups/location/open", { method: "POST" });
}

export function browseBackupFolder(): Promise<{ cancelled: boolean; path: string | null; message: string }> {
  return request("/api/backups/location/browse", { method: "POST" });
}

export function testCable(port: string): Promise<CableReport> {
  return request("/api/ports/test", { method: "POST", body: JSON.stringify({ port: port || null }) });
}

export function cloneDownload(radioId: string, port: string): Promise<CloneResult> {
  return request("/api/clone/download", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, port }),
  });
}

export function radioProgress(): Promise<RadioProgress> {
  return request("/api/radio/progress");
}

export function radioDownload(radioId: string, port: string): Promise<CloneResult> {
  return request("/api/radio/download", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, port }),
  });
}

export function clonePreview(radioId: string, channels: Channel[], settings: Record<string, string>): Promise<ClonePreview> {
  return request("/api/clone/preview", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels, settings }),
  });
}

export function cloneUpload(body: {
  radio_id: string;
  port: string;
  channels: Channel[];
  settings: Record<string, string>;
  driver_settings: SessionData["driver_settings"];
  confirm: boolean;
}): Promise<CloneResult> {
  return request("/api/clone/upload", { method: "POST", body: JSON.stringify(body) });
}

export function radioUpload(body: {
  radio_id: string;
  port: string;
  channels: Channel[];
  settings: Record<string, string>;
  driver_settings: SessionData["driver_settings"];
  confirm: boolean;
}): Promise<CloneResult> {
  return request("/api/radio/upload", { method: "POST", body: JSON.stringify(body) });
}

export function cheatsheetSource(radioId: string, channels: Channel[]): Promise<CheatsheetSource> {
  return request("/api/cheatsheet/source", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels }),
  });
}

export function backups(): Promise<BackupSummary[]> {
  return request("/api/backups");
}

export function restoreBackup(id: string): Promise<{ session: SessionData; message: string }> {
  return request(`/api/backups/${encodeURIComponent(id)}/restore`, { method: "POST" });
}

export function deleteBackup(id: string): Promise<{ ok: boolean }> {
  return request(`/api/backups/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function manualBackup(radioId: string, channels: Channel[], settings: Record<string, string>): Promise<BackupSummary> {
  return request("/api/session/backup", {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels, settings }),
  });
}

export function importFile(file: File): Promise<{ loaded: { channels: Channel[]; message: string; radio_hint: string | null; source: string }; session: SessionData }> {
  const data = new FormData();
  data.append("file", file);
  return request("/api/files/import", { method: "POST", body: data });
}

export async function downloadPost(path: string, body: unknown, fallbackName: string): Promise<{ name: string; source: string | null }> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw await parseError(res);
  const blob = await res.blob();
  const match = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") || "");
  const name = match?.[1] || fallbackName;
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return { name, source: res.headers.get("x-chirpdeck-image-source") };
}

export function settingsSchema(radioId: string): Promise<SettingGroup[]> {
  return request(`/api/settings/schema?radio_id=${encodeURIComponent(radioId)}`);
}

export function profiles(): Promise<ProfileRecord[]> {
  return request("/api/profiles");
}

export function saveProfile(body: { name: string; radio_id: string; channels: Channel[]; area: string }): Promise<ProfileRecord> {
  return request("/api/profiles", { method: "POST", body: JSON.stringify(body) });
}

export function deleteProfile(id: string): Promise<{ ok: boolean }> {
  return request(`/api/profiles/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function loadProfile(id: string): Promise<{ profile: ProfileRecord; channels: Channel[] }> {
  return request(`/api/profiles/${encodeURIComponent(id)}/load`, { method: "POST" });
}

export function updateStatus(force = false): Promise<UpdateStatus> {
  const query = force ? "?force=1" : "";
  return request(`/api/update/status${query}`, { cache: "no-store" });
}

export function updateProgress(): Promise<UpdateProgress> {
  return request("/api/update/progress", { cache: "no-store" });
}

export function applyUpdate(): Promise<{ ok: boolean; message: string }> {
  return request("/api/update/apply", { method: "POST" });
}

export function serverHealth(): Promise<ServerHealth> {
  return request("/api/health", { cache: "no-store" });
}

export function mergeProfile(id: string, radioId: string, channels: Channel[]): Promise<{ channels: Channel[]; added: number; profile: ProfileRecord }> {
  return request(`/api/profiles/${encodeURIComponent(id)}/merge`, {
    method: "POST",
    body: JSON.stringify({ radio_id: radioId, channels }),
  });
}
