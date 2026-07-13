"""Google Drive folder inspection and import helpers."""

from pathlib import Path

import gdown
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

DRIVE_IMPORT_DIR = Path.home() / "CutScriptDriveImports"
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
TRANSCRIPT_SUFFIXES = {".txt", ".srt", ".vtt"}


class DriveInspectRequest(BaseModel):
    url: str


class DriveDownloadRequest(BaseModel):
    file_id: str
    path: str


def _clean_project_key(name: str) -> str:
    stem = Path(name).stem
    for suffix in ("_16x9", "_9x16"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
    return stem


def _category(path: str) -> str:
    first = path.split("/", 1)[0].lower()
    if "highlight" in first:
        return "highlight"
    if "transcript" in first:
        return "transcript"
    if "raw" in first:
        return "raw"
    return "file"


def _file_record(item) -> dict:
    path = item.path
    suffix = Path(path).suffix.lower()
    category = _category(path)
    return {
        "id": item.id,
        "path": path,
        "name": Path(path).name,
        "category": category,
        "project_key": _clean_project_key(Path(path).name),
        "kind": "video" if suffix in VIDEO_SUFFIXES else "transcript" if suffix in TRANSCRIPT_SUFFIXES else "file",
    }


def _project_sort_key(project: dict):
    return project["title"].lower()


@router.post("/drive/inspect")
async def inspect_drive_folder(req: DriveInspectRequest):
    try:
        items = gdown.download_folder(
            url=req.url,
            output=str(DRIVE_IMPORT_DIR / "_inspect"),
            quiet=True,
            skip_download=True,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not inspect Drive folder: {e}")

    projects: dict[str, dict] = {}
    files = [_file_record(item) for item in items or []]
    for file in files:
        key = file["project_key"]
        project = projects.setdefault(key, {"id": key, "title": key, "files": []})
        project["files"].append(file)
        if file["kind"] == "video" and file["category"] == "highlight":
            project["video"] = file
        elif file["kind"] == "video" and "video" not in project:
            project["video"] = file
        elif file["kind"] == "transcript" and file["name"].endswith(".srt"):
            project["srt"] = file
        elif file["kind"] == "transcript" and "transcript" not in project:
            project["transcript"] = file

    return {
        "files": files,
        "projects": sorted(projects.values(), key=_project_sort_key),
    }


@router.post("/drive/download")
async def download_drive_file(req: DriveDownloadRequest):
    safe_path = Path(req.path)
    if safe_path.is_absolute() or ".." in safe_path.parts:
        raise HTTPException(status_code=400, detail="Invalid Drive file path.")
    output_path = DRIVE_IMPORT_DIR / safe_path
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        downloaded = gdown.download(id=req.file_id, output=str(output_path), quiet=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not download Drive file: {e}")
    if not downloaded or not output_path.exists():
        raise HTTPException(status_code=500, detail="Drive download did not produce a local file.")
    return {"path": str(output_path)}
