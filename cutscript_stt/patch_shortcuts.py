from pathlib import Path

p = Path("/Users/admin/.openclaw/workspace-personal-brand/cutscript/frontend/src/hooks/useKeyboardShortcuts.ts")
t = p.read_text()
if "inTranscript" in t:
    print("already patched")
    raise SystemExit(0)

a = "      if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT') return;\n\n      const video = getVideo();"
b = "      if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT') return;\n      const inTranscript = !!target.closest('[data-transcript-editor]');\n\n      const video = getVideo();"
if a not in t:
    raise SystemExit("block A missing")
t = t.replace(a, b, 1)

repls = [
    (
        "        case e.key === 'Delete' || e.key === 'Backspace': {",
        "        case (e.key === 'Delete' || e.key === 'Backspace') && !inTranscript: {",
    ),
    (
        "        case e.key === 'ArrowLeft' && !e.ctrlKey: {",
        "        case e.key === 'ArrowLeft' && !e.ctrlKey && !inTranscript: {",
    ),
    (
        "        case e.key === 'ArrowRight' && !e.ctrlKey: {",
        "        case e.key === 'ArrowRight' && !e.ctrlKey && !inTranscript: {",
    ),
]
for old, new in repls:
    if old not in t:
        raise SystemExit(f"missing: {old}")
    t = t.replace(old, new, 1)
p.write_text(t)
print("ok")
