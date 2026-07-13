import { useEffect, useState, useRef } from 'react';
import { useEditorStore } from './store/editorStore';
import VideoPlayer from './components/VideoPlayer';
import TranscriptEditor from './components/TranscriptEditor';
import WaveformTimeline from './components/WaveformTimeline';
import AIPanel from './components/AIPanel';
import ExportDialog from './components/ExportDialog';
import SettingsPanel from './components/SettingsPanel';
import { useKeyboardShortcuts } from './hooks/useKeyboardShortcuts';
import {
  Film,
  FolderOpen,
  Settings,
  Sparkles,
  Download,
  Loader2,
  FolderSearch,
  FileInput,
} from 'lucide-react';

const IS_ELECTRON = !!window.electronAPI;

type Panel = 'ai' | 'settings' | 'export' | null;
type DriveFile = {
  id: string;
  path: string;
  name: string;
  category: string;
  kind: string;
};
type DriveProject = {
  id: string;
  title: string;
  files: DriveFile[];
  video?: DriveFile;
  transcript?: DriveFile;
  srt?: DriveFile;
};

export default function App() {
  const {
    videoPath,
    words,
    isTranscribing,
    transcriptionProgress,
    loadVideo,
    setBackendUrl,
    setTranscription,
    setTranscribing,
    backendUrl,
  } = useEditorStore();

  const [activePanel, setActivePanel] = useState<Panel>(null);
  const [manualPath, setManualPath] = useState('');
  const [driveUrl, setDriveUrl] = useState('');
  const [driveProjects, setDriveProjects] = useState<DriveProject[]>([]);
  const [driveLoading, setDriveLoading] = useState(false);
  const [driveStatus, setDriveStatus] = useState('');
  const [openingProjectId, setOpeningProjectId] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useKeyboardShortcuts();

  useEffect(() => {
    if (IS_ELECTRON) {
      window.electronAPI!.getBackendUrl().then(setBackendUrl);
    }
  }, [setBackendUrl]);

  const handleLoadProject = async () => {
    if (!IS_ELECTRON) return;
    try {
      const projectPath = await window.electronAPI!.openProject();
      if (!projectPath) return;
      const content = await window.electronAPI!.readFile(projectPath);
      const data = JSON.parse(content);
      useEditorStore.getState().loadProject(data);
    } catch (err) {
      console.error('Failed to load project:', err);
      alert(`Failed to load project: ${err}`);
    }
  };

  const handleOpenFile = async () => {
    if (IS_ELECTRON) {
      const path = await window.electronAPI!.openFile();
      if (path) {
        loadVideo(path);
        await transcribeVideo(path);
      }
    } else {
      // Browser: use the manual path input
      const path = manualPath.trim();
      if (path) {
        loadVideo(path);
        await transcribeVideo(path);
      }
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const path = manualPath.trim();
    if (!path) return;
    loadVideo(path);
    await transcribeVideo(path);
  };

  const handleBrowserUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setTranscribing(true, 0);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const uploadRes = await fetch(`${backendUrl}/upload`, {
        method: 'POST',
        body: formData,
      });
      if (!uploadRes.ok) throw new Error(`Upload failed: ${uploadRes.statusText}`);
      const { path } = await uploadRes.json();
      loadVideo(path);
      await transcribeVideo(path);
    } catch (err) {
      console.error('Upload error:', err);
      alert(`Upload failed. Check the console for details.\n\n${err}`);
      setTranscribing(false);
    } finally {
      e.target.value = '';
    }
  };

  const transcribeVideo = async (path: string) => {
    setTranscribing(true, 0);
    try {
      const res = await fetch(`${backendUrl}/transcribe`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_path: path,
          provider: 'whisperx',
          model: 'base',
        }),
      });
      if (!res.ok) throw new Error(`Transcription failed: ${res.statusText}`);
      const data = await res.json();
      setTranscription(data);
    } catch (err) {
      console.error('Transcription error:', err);
      alert(`Transcription failed. Check the console for details.\n\n${err}`);
    } finally {
      setTranscribing(false);
    }
  };

  const inspectDrive = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const url = driveUrl.trim();
    if (!url) return;
    setDriveLoading(true);
    setDriveStatus('Scanning Drive folder...');
    try {
      const res = await fetch(`${backendUrl}/drive/inspect`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Drive scan failed');
      setDriveProjects(data.projects || []);
      setDriveStatus(`${data.projects?.length || 0} projects found`);
    } catch (err) {
      console.error('Drive import error:', err);
      setDriveStatus(`Drive scan failed: ${err}`);
    } finally {
      setDriveLoading(false);
    }
  };

  const openDriveProject = async (project: DriveProject) => {
    const file = project.video;
    if (!file) return;
    setOpeningProjectId(project.id);
    setDriveStatus(`Downloading ${file.name}...`);
    try {
      const res = await fetch(`${backendUrl}/drive/download`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ file_id: file.id, path: file.path }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Drive download failed');
      loadVideo(data.path);
      await transcribeVideo(data.path);
      setDriveStatus(`Opened ${project.title}`);
    } catch (err) {
      console.error('Drive open error:', err);
      setDriveStatus(`Open failed: ${err}`);
    } finally {
      setOpeningProjectId(null);
    }
  };

  const togglePanel = (panel: Panel) =>
    setActivePanel((prev) => (prev === panel ? null : panel));

  if (!videoPath) {
    return (
      <div className="h-screen flex bg-editor-bg overflow-hidden">
        <ProjectSidebar
          driveUrl={driveUrl}
          setDriveUrl={setDriveUrl}
          inspectDrive={inspectDrive}
          driveProjects={driveProjects}
          driveLoading={driveLoading}
          driveStatus={driveStatus}
          openDriveProject={openDriveProject}
          openingProjectId={openingProjectId}
        />
        <main className="flex-1 flex flex-col items-center justify-center gap-8 px-4 sm:px-6">
          <div className="flex flex-col items-center gap-3">
          <Film className="w-14 h-14 text-editor-accent opacity-80" />
          <h1 className="text-3xl font-semibold tracking-tight">CutScript</h1>
          <p className="text-editor-text-muted text-sm max-w-sm text-center">
            Open-source text-based video editing powered by AI.
          </p>
          <p className="text-[11px] text-editor-text-muted">Local Whisper base is used by default.</p>
        </div>

        {IS_ELECTRON ? (
          <div className="flex flex-col items-center gap-3">
            <button
              onClick={handleOpenFile}
              className="flex items-center gap-2 px-6 py-3 bg-editor-accent hover:bg-editor-accent-hover rounded-lg text-white font-medium transition-colors"
            >
              <FolderOpen className="w-5 h-5" />
              Open Video File
            </button>
            <button
              onClick={handleLoadProject}
              className="flex items-center gap-2 px-4 py-2 text-sm text-editor-text-muted hover:text-editor-text hover:bg-editor-surface rounded-lg transition-colors"
            >
              <FileInput className="w-4 h-4" />
              Load Project (.aive)
            </button>
          </div>
        ) : (
          /* Browser: manual path input */
          <div className="w-full max-w-lg space-y-3">
            <div className="flex items-center gap-2 px-3 py-1.5 bg-editor-warning/10 border border-editor-warning/30 rounded-lg">
              <span className="text-editor-warning text-xs">
                Running in browser — upload a file to the server or paste a server-side file path.
              </span>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="video/*,audio/*"
              onChange={handleBrowserUpload}
              className="hidden"
            />
            <button
              onClick={() => fileInputRef.current?.click()}
              className="w-full flex items-center justify-center gap-2 px-5 py-2.5 bg-editor-accent hover:bg-editor-accent-hover rounded-lg text-sm text-white font-medium transition-colors"
            >
              <FolderOpen className="w-4 h-4" />
              Upload Video File
            </button>
            <form onSubmit={handleManualSubmit} className="flex gap-2">
              <div className="flex-1 relative">
                <FolderSearch className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-editor-text-muted pointer-events-none" />
                <input
                  type="text"
                  value={manualPath}
                  onChange={(e) => setManualPath(e.target.value)}
                  placeholder="C:\Videos\my-video.mp4"
                  className="w-full pl-9 pr-3 py-2.5 bg-editor-surface border border-editor-border rounded-lg text-sm text-editor-text placeholder:text-editor-text-muted/40 focus:outline-none focus:border-editor-accent"
                  autoFocus
                />
              </div>
              <button
                type="submit"
                disabled={!manualPath.trim()}
                className="flex items-center gap-2 px-5 py-2.5 bg-editor-accent hover:bg-editor-accent-hover disabled:opacity-40 rounded-lg text-sm text-white font-medium transition-colors whitespace-nowrap"
              >
                <Film className="w-4 h-4" />
                Load &amp; Transcribe
              </button>
            </form>
            <p className="text-[11px] text-editor-text-muted text-center">
              Supported: MP4, AVI, MOV, MKV, WebM, M4A
            </p>
          </div>
        )}
        </main>
      </div>
    );
  }

  return (
    <div className="h-screen flex bg-editor-bg overflow-hidden">
      <ProjectSidebar
        driveUrl={driveUrl}
        setDriveUrl={setDriveUrl}
        inspectDrive={inspectDrive}
        driveProjects={driveProjects}
        driveLoading={driveLoading}
        driveStatus={driveStatus}
        openDriveProject={openDriveProject}
        openingProjectId={openingProjectId}
      />
      <div className="flex-1 flex flex-col min-w-0">
      {/* Top bar */}
      <header className="h-12 flex items-center justify-between px-4 border-b border-editor-border shrink-0">
        <div className="flex items-center gap-3">
          <Film className="w-5 h-5 text-editor-accent" />
          <span className="text-sm font-medium truncate max-w-[300px]">
            {videoPath.split(/[\\/]/).pop()}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <ToolbarButton
            icon={<FolderOpen className="w-4 h-4" />}
            label="Open"
            onClick={IS_ELECTRON ? handleOpenFile : () => useEditorStore.getState().reset()}
          />
          <ToolbarButton
            icon={<Sparkles className="w-4 h-4" />}
            label="AI"
            active={activePanel === 'ai'}
            onClick={() => togglePanel('ai')}
            disabled={words.length === 0}
          />
          <ToolbarButton
            icon={<Download className="w-4 h-4" />}
            label="Export"
            active={activePanel === 'export'}
            onClick={() => togglePanel('export')}
            disabled={words.length === 0}
          />
          <ToolbarButton
            icon={<Settings className="w-4 h-4" />}
            label="Settings"
            active={activePanel === 'settings'}
            onClick={() => togglePanel('settings')}
          />
        </div>
      </header>

      {/* Main content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: video + transcript */}
        <div className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 flex min-h-0">
            {/* Video player */}
            <div className="w-1/2 p-3 flex items-center justify-center bg-black/20">
              <VideoPlayer />
            </div>

            {/* Transcript */}
            <div className="w-1/2 border-l border-editor-border flex flex-col min-h-0">
              {isTranscribing ? (
                <div className="flex-1 flex flex-col items-center justify-center gap-4">
                  <Loader2 className="w-8 h-8 text-editor-accent animate-spin" />
                  <p className="text-sm text-editor-text-muted">
                    Transcribing... {Math.round(transcriptionProgress)}%
                  </p>
                </div>
              ) : words.length > 0 ? (
                <TranscriptEditor />
              ) : (
                <div className="flex-1 flex items-center justify-center text-editor-text-muted text-sm">
                  No transcript yet
                </div>
              )}
            </div>
          </div>

          {/* Waveform timeline */}
          <div className="h-32 border-t border-editor-border shrink-0">
            <WaveformTimeline />
          </div>
        </div>

        {/* Right panel (AI / Export / Settings) */}
        {activePanel && (
          <div className="w-80 border-l border-editor-border overflow-y-auto shrink-0">
            {activePanel === 'ai' && <AIPanel />}
            {activePanel === 'export' && <ExportDialog />}
            {activePanel === 'settings' && <SettingsPanel />}
          </div>
        )}
      </div>
      </div>
    </div>
  );
}

function ProjectSidebar({
  driveUrl,
  setDriveUrl,
  inspectDrive,
  driveProjects,
  driveLoading,
  driveStatus,
  openDriveProject,
  openingProjectId,
}: {
  driveUrl: string;
  setDriveUrl: (value: string) => void;
  inspectDrive: (e?: React.FormEvent) => void;
  driveProjects: DriveProject[];
  driveLoading: boolean;
  driveStatus: string;
  openDriveProject: (project: DriveProject) => void;
  openingProjectId: string | null;
}) {
  return (
    <aside className="w-40 sm:w-72 shrink-0 border-r border-editor-border bg-editor-surface/80 flex flex-col min-h-0">
      <div className="p-2 sm:p-3 border-b border-editor-border">
        <div className="flex items-center gap-2 mb-2">
          <Film className="w-4 h-4 text-editor-accent" />
          <span className="text-xs font-semibold">Projects</span>
        </div>
        <form onSubmit={inspectDrive} className="space-y-2">
          <input
            value={driveUrl}
            onChange={(e) => setDriveUrl(e.target.value)}
            placeholder="Google Drive folder"
            className="w-full px-2 py-1.5 bg-editor-bg border border-editor-border rounded text-[11px] text-editor-text placeholder:text-editor-text-muted/50 focus:outline-none focus:border-editor-accent"
          />
          <button
            type="submit"
            disabled={driveLoading || !driveUrl.trim()}
            className="w-full flex items-center justify-center gap-1 px-2 py-1.5 bg-editor-accent hover:bg-editor-accent-hover disabled:opacity-40 rounded text-[11px] text-white font-medium transition-colors"
          >
            {driveLoading ? <Loader2 className="w-3 h-3 animate-spin" /> : <FolderSearch className="w-3 h-3" />}
            Scan
          </button>
        </form>
        {driveStatus && <p className="mt-2 text-[10px] text-editor-text-muted break-words">{driveStatus}</p>}
      </div>
      <div className="flex-1 overflow-y-auto p-1.5 sm:p-2 space-y-1.5">
        {driveProjects.map((project) => (
          <button
            key={project.id}
            onClick={() => openDriveProject(project)}
            disabled={!project.video || openingProjectId === project.id}
            className="w-full text-left p-2 rounded border border-editor-border bg-editor-bg hover:border-editor-accent disabled:opacity-50 transition-colors"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-medium truncate">{project.title}</span>
              {openingProjectId === project.id && <Loader2 className="w-3 h-3 animate-spin text-editor-accent" />}
            </div>
            <div className="mt-1 flex gap-1 text-[9px] text-editor-text-muted">
              {project.video && <span>video</span>}
              {project.srt && <span>srt</span>}
              {project.transcript && <span>txt</span>}
            </div>
          </button>
        ))}
      </div>
    </aside>
  );
}

function ToolbarButton({
  icon,
  label,
  active,
  onClick,
  disabled,
}: {
  icon: React.ReactNode;
  label: string;
  active?: boolean;
  onClick: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      title={label}
      className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
        active
          ? 'bg-editor-accent text-white'
          : 'text-editor-text-muted hover:text-editor-text hover:bg-editor-surface'
      } ${disabled ? 'opacity-40 cursor-not-allowed' : ''}`}
    >
      {icon}
      {label}
    </button>
  );
}
