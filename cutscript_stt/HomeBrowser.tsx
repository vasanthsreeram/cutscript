import { useMemo, useState } from 'react';
import {
  ArrowLeft,
  FileText,
  FileVideo,
  Film,
  Folder,
  FolderOpen,
  FolderSearch,
  HardDrive,
  Loader2,
} from 'lucide-react';

export type DriveFile = {
  id: string;
  path: string;
  name: string;
  category: string;
  kind: string;
  local?: boolean;
};

export type DriveProject = {
  id: string;
  title: string;
  files: DriveFile[];
  video?: DriveFile;
  transcript?: DriveFile;
  srt?: DriveFile;
};

export default function HomeBrowser({
  driveUrl,
  setDriveUrl,
  inspectDrive,
  driveProjects,
  driveLoading,
  driveStatus,
  openingId,
  onOpenFile,
  onUploadClick,
  manualPath,
  setManualPath,
  onManualSubmit,
}: {
  driveUrl: string;
  setDriveUrl: (v: string) => void;
  inspectDrive: (e?: React.FormEvent) => void;
  driveProjects: DriveProject[];
  driveLoading: boolean;
  driveStatus: string;
  openingId: string | null;
  onOpenFile: (file: DriveFile) => void;
  onUploadClick: () => void;
  manualPath: string;
  setManualPath: (v: string) => void;
  onManualSubmit: (e: React.FormEvent) => void;
}) {
  const [openId, setOpenId] = useState<string | null>(null);
  const current = useMemo(
    () => driveProjects.find((p) => p.id === openId) || null,
    [driveProjects, openId],
  );

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-editor-bg">
      <header className="shrink-0 border-b border-editor-border px-4 py-3 space-y-3">
        <div className="flex items-center gap-3">
          <Film className="w-6 h-6 text-editor-accent" />
          <div>
            <h1 className="text-base font-semibold leading-tight">CutScript</h1>
            <p className="text-[11px] text-editor-text-muted">My Drive</p>
          </div>
        </div>
        <form onSubmit={inspectDrive} className="flex gap-2">
          <input
            value={driveUrl}
            onChange={(e) => setDriveUrl(e.target.value)}
            placeholder="Google Drive folder URL"
            className="flex-1 px-3 py-2 bg-editor-surface border border-editor-border rounded-lg text-xs focus:outline-none focus:border-editor-accent"
          />
          <button
            type="submit"
            disabled={driveLoading || !driveUrl.trim()}
            className="px-3 py-2 bg-editor-accent hover:bg-editor-accent-hover disabled:opacity-40 rounded-lg text-xs text-white font-medium inline-flex items-center gap-1"
          >
            {driveLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FolderSearch className="w-3.5 h-3.5" />}
            Scan
          </button>
          <button
            type="button"
            onClick={onUploadClick}
            className="px-3 py-2 border border-editor-border rounded-lg text-xs font-medium hover:bg-editor-surface inline-flex items-center gap-1"
          >
            <FolderOpen className="w-3.5 h-3.5" />
            Upload
          </button>
        </form>
        <form onSubmit={onManualSubmit} className="flex gap-2">
          <input
            value={manualPath}
            onChange={(e) => setManualPath(e.target.value)}
            placeholder="Or paste a server path…"
            className="flex-1 px-3 py-2 bg-editor-surface border border-editor-border rounded-lg text-xs focus:outline-none focus:border-editor-accent"
          />
          <button
            type="submit"
            disabled={!manualPath.trim()}
            className="px-3 py-2 border border-editor-border rounded-lg text-xs disabled:opacity-40"
          >
            Open path
          </button>
        </form>
        {driveStatus && <p className="text-[11px] text-editor-text-muted">{driveStatus}</p>}
      </header>

      <div className="px-4 py-2 text-xs text-editor-text-muted flex items-center gap-1 border-b border-editor-border">
        <button type="button" className="hover:text-editor-text" onClick={() => setOpenId(null)}>
          My Drive
        </button>
        {current && (
          <>
            <span>/</span>
            <span className="text-editor-text font-medium truncate">{current.title}</span>
          </>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {current ? (
          <div>
            <button
              type="button"
              onClick={() => setOpenId(null)}
              className="mb-3 inline-flex items-center gap-1 text-xs text-editor-text-muted hover:text-editor-text"
            >
              <ArrowLeft className="w-3.5 h-3.5" /> All projects
            </button>
            <FileGrid files={current.files} openingId={openingId} onOpenFile={onOpenFile} />
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3">
            {driveProjects.map((project) => {
              const videos = project.files.filter((f) => f.kind === 'video').length;
              const other = project.files.length - videos;
              return (
                <button
                  key={project.id}
                  type="button"
                  onClick={() => setOpenId(project.id)}
                  className="group text-left rounded-xl border border-editor-border bg-editor-surface p-3 hover:border-editor-accent hover:shadow-sm transition-colors"
                >
                  <div className="h-16 rounded-lg bg-editor-bg flex items-center justify-center mb-2">
                    <Folder className="w-10 h-10 text-editor-accent/80 group-hover:text-editor-accent" />
                  </div>
                  <div className="text-xs font-medium truncate" title={project.title}>
                    {project.title}
                  </div>
                  <div className="text-[10px] text-editor-text-muted mt-0.5">
                    {videos} video{videos === 1 ? '' : 's'}
                    {other ? ` · ${other} other` : ''}
                  </div>
                </button>
              );
            })}
            {driveProjects.length === 0 && !driveLoading && (
              <div className="col-span-full text-sm text-editor-text-muted py-12 text-center">
                Scan a Google Drive folder or upload a video to start.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function FileGrid({
  files,
  openingId,
  onOpenFile,
}: {
  files: DriveFile[];
  openingId: string | null;
  onOpenFile: (file: DriveFile) => void;
}) {
  if (files.length === 0) {
    return <p className="text-sm text-editor-text-muted">This folder is empty.</p>;
  }
  return (
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3">
      {files.map((file) => {
        const busy = openingId === file.id || openingId === file.path;
        const Icon = file.kind === 'video' ? FileVideo : file.kind === 'transcript' ? FileText : HardDrive;
        return (
          <button
            key={file.id + file.path}
            type="button"
            disabled={busy}
            onClick={() => onOpenFile(file)}
            className="text-left rounded-xl border border-editor-border bg-editor-surface p-3 hover:border-editor-accent disabled:opacity-50 transition-colors"
          >
            <div className="h-16 rounded-lg bg-editor-bg flex items-center justify-center mb-2">
              {busy ? (
                <Loader2 className="w-7 h-7 animate-spin text-editor-accent" />
              ) : (
                <Icon className="w-8 h-8 text-editor-accent" />
              )}
            </div>
            <div className="text-xs font-medium truncate" title={file.name}>
              {file.name}
            </div>
            <div className="text-[10px] text-editor-text-muted mt-0.5 capitalize">
              {file.kind}
              {file.category && file.category !== 'file' ? ` · ${file.category}` : ''}
            </div>
          </button>
        );
      })}
    </div>
  );
}
