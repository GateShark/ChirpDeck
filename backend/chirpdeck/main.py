"""FastAPI app. Serves the API and, when built, the React UI on one port."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from chirpdeck import __version__
from chirpdeck.backups import backup_file, delete_backup, list_backups, restore_channels
from chirpdeck.channels import apply_guardrails, cleanup_channels, diff_channels, port_channels, validate_channels
from chirpdeck.cheatsheet import cheatsheet_source, render_cheatsheet
from chirpdeck.engine import (
    ApiError,
    add_guarded,
    bootstrap,
    clone_download,
    clone_preview,
    clone_upload,
    engine_status,
    export_csv,
    export_image,
    import_bytes,
    list_radios,
    merge_profile_channels,
    remember_import,
    resolve_radio,
    run_finder,
)
from chirpdeck.interop import NeedsChirpImage
from chirpdeck.models import Channel, DriverSetting, SessionData
from chirpdeck.progress import radio_progress
from chirpdeck.paths import (
    backup_location_info,
    backups_dir,
    browse_backup_folder,
    open_backup_folder,
    repo_root,
    reset_backup_dir,
    set_backup_dir,
)
from chirpdeck.serial_diag import diagnose, recommend_port
from chirpdeck.settings_catalog import schema_for
from chirpdeck.store import delete_profile, get_profile, list_profiles, load_session, save_session, update_session, upsert_profile
from chirpdeck import updater

DIST = repo_root() / "frontend" / "dist"

MISSING_UI = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>ChirpDeck</title></head>
<body style="font-family: sans-serif; background:#0b0e14; color:#e8edf7; padding:40px">
<h1>ChirpDeck API is running</h1>
<p>The browser UI has not been built yet. From the repository root:</p>
<pre>cd frontend &amp;&amp; npm install &amp;&amp; npm run build</pre>
<p>Then start again with <code>./start-ubuntu.sh</code> or <code>start-windows.bat</code>.</p>
<p>API docs: <a href="/docs" style="color:#2fe3c5">/docs</a></p>
</body></html>"""


class ChannelsBody(BaseModel):
    radio_id: str
    channels: list[Channel] = Field(default_factory=list)
    settings: dict[str, str] = Field(default_factory=dict)


class CleanupBody(ChannelsBody):
    remove_duplicates: bool = False
    compact: bool = False
    trim_names: bool = False
    apply_guardrails: bool = False


class PortBody(BaseModel):
    channels: list[Channel]
    source_radio_id: str
    target_radio_id: str


class DiffBody(BaseModel):
    before: list[Channel] = Field(default_factory=list)
    after: list[Channel] = Field(default_factory=list)
    before_settings: dict[str, str] = Field(default_factory=dict)
    after_settings: dict[str, str] = Field(default_factory=dict)


class FinderBody(BaseModel):
    query: str = ""
    service: str = "all"
    only_compatible: bool = True
    radio_id: str = "baofeng-k6"
    limit: int = 160


class PortTestBody(BaseModel):
    port: str | None = None


class DetectBody(BaseModel):
    port: str = ""
    manual: bool = False
    force: bool = False


class BackupLocationBody(BaseModel):
    path: str = ""


class CloneBody(BaseModel):
    radio_id: str = "baofeng-k6"
    port: str = ""
    channels: list[Channel] = Field(default_factory=list)
    settings: dict[str, str] = Field(default_factory=dict)
    driver_settings: list[DriverSetting] = Field(default_factory=list)
    confirm: bool = False


class PrepareBody(BaseModel):
    radio_id: str
    channel: Channel
    channels: list[Channel] = Field(default_factory=list)


class ProfileBody(BaseModel):
    name: str
    radio_id: str
    channels: list[Channel]
    area: str = ""
    profile_id: str | None = None


class ProfileApplyBody(BaseModel):
    radio_id: str
    channels: list[Channel] = Field(default_factory=list)


class CheatBody(BaseModel):
    radio_id: str
    channels: list[Channel]


def create_app() -> FastAPI:
    app = FastAPI(title="ChirpDeck", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ApiError)
    async def _api_error(_request, exc: ApiError):
        detail = jsonable_encoder({"code": exc.code, "message": exc.message, **exc.extra})
        return JSONResponse(status_code=exc.status, content={"detail": detail})

    @app.get("/api/health")
    def health():
        status = engine_status()
        commit = ""
        try:
            summary = updater.local_commit_summary()
            if summary:
                commit = summary["short"]
        except Exception:
            commit = ""
        return {
            "ok": True,
            "version": __version__,
            "engine": status.mode,
            "label": status.label,
            "commit": commit,
            "pid": os.getpid(),
        }

    @app.get("/api/update/status")
    def get_update_status(force: str = "0"):
        bypass = str(force).strip().lower() in {"1", "true", "yes", "on"}
        return updater.update_status(force=bypass)

    @app.get("/api/update/progress")
    def get_update_progress():
        return updater.update_progress()

    @app.post("/api/update/apply")
    def post_update_apply():
        result = updater.apply_update()
        if not result.get("ok"):
            raise HTTPException(
                status_code=409,
                detail={"code": result.get("code", "update_blocked"), "message": result.get("message", "ChirpDeck didn't update.")},
            )
        return result

    @app.get("/api/bootstrap")
    def get_bootstrap():
        return bootstrap()

    @app.get("/api/engine")
    def get_engine():
        return engine_status()

    @app.get("/api/radios")
    def get_radios():
        return list_radios()

    @app.get("/api/radios/{radio_id}")
    def get_radio(radio_id: str):
        return resolve_radio(radio_id)

    @app.get("/api/session")
    def get_session():
        return load_session()

    @app.put("/api/session")
    def put_session(body: SessionData):
        return update_session(body)

    @app.post("/api/channels/validate")
    def post_validate(body: ChannelsBody):
        radio = resolve_radio(body.radio_id)
        issues = validate_channels(radio, body.channels)
        return {"radio": radio, "issues": issues, "ready": not any(issue.level == "error" for issue in issues)}

    @app.post("/api/channels/guardrails")
    def post_guardrails(body: ChannelsBody):
        radio = resolve_radio(body.radio_id)
        channels, notes = apply_guardrails(radio, body.channels)
        return {"channels": channels, "notes": notes}

    @app.post("/api/channels/cleanup")
    def post_cleanup(body: CleanupBody):
        radio = resolve_radio(body.radio_id)
        channels, report = cleanup_channels(
            radio,
            body.channels,
            remove_dupes=body.remove_duplicates,
            compact=body.compact,
            trim=body.trim_names,
            guardrails=body.apply_guardrails,
        )
        report["channels"] = channels
        report["issues"] = validate_channels(radio, channels)
        return report

    @app.post("/api/channels/port")
    def post_port(body: PortBody):
        source = resolve_radio(body.source_radio_id)
        target = resolve_radio(body.target_radio_id)
        return port_channels(body.channels, source, target)

    @app.post("/api/channels/diff")
    def post_diff(body: DiffBody):
        return diff_channels(body.before, body.after, body.before_settings, body.after_settings)

    @app.post("/api/channels/prepare")
    def post_prepare(body: PrepareBody):
        channel = add_guarded(body.radio_id, body.channel, body.channels)
        return {"channel": channel}

    @app.post("/api/finder/search")
    def post_finder(body: FinderBody):
        return run_finder(body.query, body.service, body.only_compatible, body.radio_id, body.limit)

    @app.get("/api/ports")
    def get_ports():
        report = diagnose(engine_mode=engine_status().mode)
        return {"ports": report.ports, "dialout": report.dialout, "platform": report.platform_label}

    @app.post("/api/ports/test")
    def post_test_port(body: PortTestBody):
        return diagnose(body.port, engine_mode=engine_status().mode)

    @app.post("/api/ports/detect")
    def post_detect_port(body: DetectBody):
        report = diagnose(engine_mode=engine_status().mode)
        return recommend_port(report.ports, body.port, manual=body.manual, force=body.force)

    @app.post("/api/clone/download")
    def post_download(body: CloneBody):
        return clone_download(body.radio_id, body.port)

    @app.post("/api/clone/preview")
    def post_preview(body: CloneBody):
        return clone_preview(body.radio_id, body.channels, body.settings)

    @app.post("/api/clone/upload")
    def post_upload(body: CloneBody):
        return clone_upload(body.radio_id, body.port, body.channels, body.settings, body.driver_settings, body.confirm)

    # Sync handlers run in the threadpool so a serial clone does not block the
    # event loop. GET /api/radio/progress can then answer while the clone runs.
    @app.get("/api/radio/progress")
    def get_radio_progress():
        return radio_progress.snapshot()

    @app.post("/api/radio/download")
    def post_radio_download(body: CloneBody):
        return clone_download(body.radio_id, body.port)

    @app.post("/api/radio/upload")
    def post_radio_upload(body: CloneBody):
        return clone_upload(body.radio_id, body.port, body.channels, body.settings, body.driver_settings, body.confirm)

    @app.get("/api/backups/location")
    def get_backup_location():
        return backup_location_info()

    @app.put("/api/backups/location")
    def put_backup_location(body: BackupLocationBody):
        try:
            return set_backup_dir(body.path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "bad_backup_dir", "message": str(exc)}) from exc

    @app.post("/api/backups/location/reset")
    def post_reset_backup_location():
        return reset_backup_dir()

    @app.post("/api/backups/location/open")
    def post_open_backup_location():
        try:
            return open_backup_folder()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "open_failed", "message": str(exc)}) from exc

    @app.post("/api/backups/location/browse")
    def post_browse_backup_location():
        try:
            return browse_backup_folder()
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail={"code": "picker_unavailable", "message": str(exc)}) from exc

    @app.get("/api/backups")
    def get_backups():
        return list_backups()

    @app.get("/api/backups/{backup_id}")
    def get_one_backup(backup_id: str):
        try:
            summary, channels, settings = restore_channels(backup_id)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_backup", "message": str(exc)}) from exc
        return {"backup": summary, "channels": channels, "settings": settings}

    @app.post("/api/backups/{backup_id}/restore")
    def post_restore(backup_id: str):
        try:
            summary, channels, settings = restore_channels(backup_id)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_backup", "message": str(exc)}) from exc
        session = load_session()
        session.channels = channels
        session.settings = settings
        if any(radio.id == summary.radio_id for radio in list_radios()):
            session.radio_id = summary.radio_id
        session.baseline_backup_id = summary.id
        session.baseline_image = str(backups_dir() / summary.id / "snapshot.img")
        save_session(session)
        return {"backup": summary, "session": session, "message": f"Restored {summary.channel_count} channel(s) from {summary.created_at}."}

    @app.delete("/api/backups/{backup_id}")
    def remove_backup(backup_id: str):
        try:
            delete_backup(backup_id)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_backup", "message": str(exc)}) from exc
        return {"ok": True}

    @app.get("/api/backups/{backup_id}/file")
    def download_backup_file(backup_id: str, kind: str = Query("csv")):
        try:
            data, media, filename = backup_file(backup_id, kind)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_backup", "message": str(exc)}) from exc
        return Response(content=data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    @app.post("/api/session/backup")
    def post_manual_backup(body: ChannelsBody):
        radio = resolve_radio(body.radio_id)
        from chirpdeck.backups import create_backup
        summary = create_backup(
            channels=body.channels,
            radio=radio,
            settings=body.settings,
            kind="manual",
            note="Manual snapshot from the backup drawer.",
            simulated=engine_status().mode != "chirp",
        )
        session = load_session()
        session.channels = body.channels
        session.settings = body.settings or session.settings
        session.radio_id = radio.id
        save_session(session)
        return summary

    @app.post("/api/files/import")
    async def post_import(file: UploadFile = File(...)):
        raw = await file.read()
        if len(raw) > 20_000_000:
            raise HTTPException(status_code=413, detail={"code": "too_large", "message": "File is larger than 20 MB."})
        try:
            loaded = import_bytes(raw, file.filename or "radio.img")
        except NeedsChirpImage as exc:
            raise HTTPException(
                status_code=409,
                detail={"code": "needs_chirp", "message": str(exc), "metadata": exc.metadata},
            ) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "bad_file", "message": str(exc)}) from exc
        session = remember_import(loaded, file.filename or "radio.img")
        return {"loaded": loaded, "session": session}

    @app.post("/api/files/export.csv")
    def post_export_csv(body: ChannelsBody):
        data = export_csv(body.channels)
        return Response(
            content=data,
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="chirpdeck.csv"'},
        )

    @app.post("/api/files/export.img")
    def post_export_img(body: ChannelsBody):
        radio = resolve_radio(body.radio_id)
        session = load_session()
        data, source = export_image(body.channels, radio, body.settings, session.baseline_image)
        filename = "chirpdeck.img" if source == "chirpdeck" else f"{radio.id}.img"
        return Response(
            content=data,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-ChirpDeck-Image-Source": source,
            },
        )

    @app.get("/api/settings/schema")
    def get_settings(radio_id: str = "baofeng-k6"):
        session = load_session()
        values = session.settings if session.radio_id == radio_id else None
        return schema_for(radio_id, values)

    @app.get("/api/profiles")
    def get_profiles():
        return list_profiles()

    @app.post("/api/profiles")
    def post_profile(body: ProfileBody):
        return upsert_profile(body.name, body.radio_id, body.channels, body.area, body.profile_id)

    @app.delete("/api/profiles/{profile_id}")
    def remove_profile(profile_id: str):
        try:
            delete_profile(profile_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_profile", "message": "Profile not found."}) from exc
        return {"ok": True}

    @app.post("/api/profiles/{profile_id}/load")
    def load_profile(profile_id: str):
        try:
            profile = get_profile(profile_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_profile", "message": "Profile not found."}) from exc
        return {"profile": profile, "channels": profile.channels}

    @app.post("/api/profiles/{profile_id}/merge")
    def merge_profile(profile_id: str, body: ProfileApplyBody):
        try:
            profile = get_profile(profile_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail={"code": "missing_profile", "message": "Profile not found."}) from exc
        channels, added = merge_profile_channels(body.radio_id, body.channels, profile.channels)
        return {"channels": channels, "added": added, "profile": profile}

    @app.post("/api/cheatsheet/source")
    def post_cheatsheet_source(body: CheatBody):
        channels, caption, summary = cheatsheet_source(body.channels)
        radio = resolve_radio(summary.radio_id if summary else body.radio_id)
        return {"channels": channels, "caption": caption, "radio": radio, "backup": summary}

    @app.post("/api/cheatsheet")
    def post_cheatsheet(body: CheatBody):
        channels, caption, summary = cheatsheet_source(body.channels)
        radio = resolve_radio(summary.radio_id if summary else body.radio_id)
        html_doc = render_cheatsheet(radio, channels, caption)
        filename = "chirpdeck-cheatsheet.html"
        return Response(
            content=html_doc,
            media_type="text/html",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    assets = DIST / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    def index():
        index_file = DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return HTMLResponse(MISSING_UI)

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = DIST / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        index_file = DIST / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
        return HTMLResponse(MISSING_UI)

    return app


app = create_app()


def main() -> None:
    import uvicorn
    host = "127.0.0.1"
    port = int(__import__("os").environ.get("CHIRPDECK_PORT", "8765"))
    uvicorn.run("chirpdeck.main:app", host=host, port=port, app_dir=str(Path(__file__).resolve().parents[1]))


if __name__ == "__main__":
    main()
