import { useCallback, useRef, useEffect, useMemo, useState } from 'react';
import { useEditorStore } from '../store/editorStore';
import { Trash2, RotateCcw } from 'lucide-react';

type Caret = number; // 0..words.length, sits between words

export default function TranscriptEditor() {
  const words = useEditorStore((s) => s.words);
  const segments = useEditorStore((s) => s.segments);
  const deletedRanges = useEditorStore((s) => s.deletedRanges);
  const selectedWordIndices = useEditorStore((s) => s.selectedWordIndices);
  const hoveredWordIndex = useEditorStore((s) => s.hoveredWordIndex);
  const setSelectedWordIndices = useEditorStore((s) => s.setSelectedWordIndices);
  const setHoveredWordIndex = useEditorStore((s) => s.setHoveredWordIndex);
  const deleteSelectedWords = useEditorStore((s) => s.deleteSelectedWords);
  const deleteWordRange = useEditorStore((s) => s.deleteWordRange);
  const restoreRange = useEditorStore((s) => s.restoreRange);
  const getWordAtTime = useEditorStore((s) => s.getWordAtTime);

  const dragOrigin = useRef<Caret | null>(null);
  const wasDragging = useRef(false);
  const paneRef = useRef<HTMLDivElement>(null);

  const [caret, setCaret] = useState<Caret>(0);
  const [anchor, setAnchor] = useState<Caret | null>(null);
  const [focused, setFocused] = useState(false);
  const [activeWordIndex, setActiveWordIndex] = useState(-1);

  const deletedSet = useMemo(() => {
    const s = new Set<number>();
    for (const range of deletedRanges) {
      for (const idx of range.wordIndices) s.add(idx);
    }
    return s;
  }, [deletedRanges]);

  const selectedSet = useMemo(() => new Set(selectedWordIndices), [selectedWordIndices]);

  const selectBetween = useCallback(
    (a: Caret, b: Caret) => {
      const lo = Math.min(a, b);
      const hi = Math.max(a, b);
      const indices: number[] = [];
      for (let i = lo; i < hi; i++) {
        if (!deletedSet.has(i)) indices.push(i);
      }
      setSelectedWordIndices(indices);
    },
    [deletedSet, setSelectedWordIndices],
  );

  const placeCaret = useCallback(
    (pos: Caret, extend: boolean) => {
      const next = Math.max(0, Math.min(words.length, pos));
      if (extend) {
        const from = anchor ?? caret;
        setAnchor(from);
        setCaret(next);
        selectBetween(from, next);
      } else {
        setAnchor(null);
        setCaret(next);
        setSelectedWordIndices([]);
      }
    },
    [anchor, caret, selectBetween, setSelectedWordIndices, words.length],
  );

  const caretFromClick = (index: number, clientX: number, el: HTMLElement): Caret => {
    const rect = el.getBoundingClientRect();
    const after = clientX > rect.left + rect.width / 2;
    return after ? index + 1 : index;
  };

  const seekToWord = (index: number) => {
    const word = words[index];
    const video = document.querySelector('video');
    if (word && video) video.currentTime = word.start + 0.01;
  };

  const viewSegments = useMemo(() => {
    if (segments.length > 0) return segments;
    if (words.length === 0) return [];
    return [
      {
        id: 0,
        start: words[0].start,
        end: words[words.length - 1].end,
        text: words.map((w) => w.word).join(' '),
        words,
        globalStartIndex: 0,
      },
    ];
  }, [segments, words]);

  useEffect(() => {
    if (words.length === 0) return;
    const interval = setInterval(() => {
      const video = document.querySelector('video') as HTMLVideoElement | null;
      if (!video) return;
      const idx = getWordAtTime(video.currentTime);
      setActiveWordIndex((prev) => (prev === idx ? prev : idx));
    }, 250);
    return () => clearInterval(interval);
  }, [words, getWordAtTime]);

  useEffect(() => {
    if (activeWordIndex < 0 || focused) return;
    document.getElementById(`word-${activeWordIndex}`)?.scrollIntoView({
      block: 'nearest',
      behavior: 'smooth',
    });
  }, [activeWordIndex, focused]);

  const wordFromPoint = (clientX: number, clientY: number) => {
    const hit = document.elementFromPoint(clientX, clientY);
    const el = hit?.closest?.("[data-word-index]") as HTMLElement | null;
    if (!el) return null;
    const index = Number(el.dataset.wordIndex);
    if (Number.isNaN(index)) return null;
    return { index, el };
  };

  const handlePointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      const hit = wordFromPoint(e.clientX, e.clientY);
      if (!hit) return;
      e.preventDefault();
      paneRef.current?.focus();
      paneRef.current?.setPointerCapture(e.pointerId);
      wasDragging.current = false;
      const pos = caretFromClick(hit.index, e.clientX, hit.el);
      if (e.shiftKey) {
        const from = anchor ?? caret;
        setAnchor(from);
        setCaret(pos);
        selectBetween(from, pos);
      } else {
        dragOrigin.current = pos;
        setAnchor(pos);
        setCaret(pos);
        setSelectedWordIndices([]);
      }
    },
    [anchor, caret, selectBetween, setSelectedWordIndices],
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      const hit = wordFromPoint(e.clientX, e.clientY);
      if (hit) setHoveredWordIndex(hit.index);
      if (dragOrigin.current === null || !hit) return;
      wasDragging.current = true;
      const pos = caretFromClick(hit.index, e.clientX, hit.el);
      setCaret(pos);
      selectBetween(dragOrigin.current, pos);
    },
    [selectBetween, setHoveredWordIndex],
  );

  const handlePointerUp = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (dragOrigin.current !== null && !wasDragging.current) {
        const word = dragOrigin.current > 0 ? dragOrigin.current - 1 : dragOrigin.current;
        if (words[word]) seekToWord(word);
      }
      dragOrigin.current = null;
      wasDragging.current = false;
      try {
        paneRef.current?.releasePointerCapture(e.pointerId);
      } catch {
        /* already released */
      }
    },
    [words],
  );

  const deleteSelectionOrWord = useCallback(
    (dir: 'back' | 'fwd') => {
      if (selectedWordIndices.length > 0) {
        const sorted = [...selectedWordIndices].sort((a, b) => a - b);
        deleteSelectedWords();
        setCaret(sorted[0]);
        setAnchor(null);
        return;
      }
      if (dir === 'back') {
        for (let i = caret - 1; i >= 0; i--) {
          if (!deletedSet.has(i)) {
            deleteWordRange(i, i);
            setCaret(i);
            return;
          }
        }
      } else {
        for (let i = caret; i < words.length; i++) {
          if (!deletedSet.has(i)) {
            deleteWordRange(i, i);
            return;
          }
        }
      }
    },
    [caret, deleteSelectedWords, deleteWordRange, deletedSet, selectedWordIndices, words.length],
  );

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        e.stopPropagation();
        placeCaret(caret - 1, e.shiftKey);
        return;
      }
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        e.stopPropagation();
        placeCaret(caret + 1, e.shiftKey);
        return;
      }
      if (e.key === 'Home') {
        e.preventDefault();
        e.stopPropagation();
        placeCaret(0, e.shiftKey);
        return;
      }
      if (e.key === 'End') {
        e.preventDefault();
        e.stopPropagation();
        placeCaret(words.length, e.shiftKey);
        return;
      }
      if (e.key === 'Backspace') {
        e.preventDefault();
        e.stopPropagation();
        deleteSelectionOrWord('back');
        return;
      }
      if (e.key === 'Delete') {
        e.preventDefault();
        e.stopPropagation();
        deleteSelectionOrWord('fwd');
        return;
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'a') {
        e.preventDefault();
        e.stopPropagation();
        setAnchor(0);
        setCaret(words.length);
        selectBetween(0, words.length);
        return;
      }
    },
    [caret, deleteSelectionOrWord, placeCaret, selectBetween, words.length],
  );

  const getRangeForWord = useCallback(
    (wordIndex: number) => deletedRanges.find((r) => r.wordIndices.includes(wordIndex)),
    [deletedRanges],
  );

  const renderSegment = useCallback(
    (index: number) => {
      const segment = viewSegments[index];
      if (!segment) return null;
      const start = segment.globalStartIndex ?? 0;
      return (
        <div className="mb-3 px-4">
          {segment.speaker && (
            <div className="text-xs text-editor-accent font-medium mb-1">{segment.speaker}</div>
          )}
          <p className="text-sm leading-relaxed">
            {segment.words.map((word, localIndex) => {
              const globalIndex = start + localIndex;
              const isDeleted = deletedSet.has(globalIndex);
              const isSelected = selectedSet.has(globalIndex);
              const isActive = globalIndex === activeWordIndex;
              const isHovered = globalIndex === hoveredWordIndex;
              const deletedRange = isDeleted ? getRangeForWord(globalIndex) : null;
              const caretHere = focused && caret === globalIndex;
              const caretAfter =
                focused &&
                localIndex === segment.words.length - 1 &&
                caret === start + segment.words.length;

              return (
                <span key={globalIndex} className="relative">
                  {caretHere && <span className="cutscript-caret" aria-hidden />}
                  <span
                    id={`word-${globalIndex}`}
                    data-word-index={globalIndex}
                    className={`
                      relative px-[2px] py-[1px] rounded cursor-text transition-colors
                      ${isDeleted ? 'line-through text-editor-text-muted/40 bg-editor-word-deleted' : ''}
                      ${isSelected && !isDeleted ? 'bg-editor-word-selected text-white' : ''}
                      ${isActive && !isDeleted && !isSelected ? 'bg-editor-accent/20 text-editor-accent' : ''}
                      ${isHovered && !isDeleted && !isSelected && !isActive ? 'bg-editor-word-hover' : ''}
                    `}
                  >
                    {word.word}
                    {isDeleted && isHovered && deletedRange && (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          restoreRange(deletedRange.id);
                        }}
                        className="absolute -top-5 left-1/2 -translate-x-1/2 flex items-center gap-0.5 px-1.5 py-0.5 bg-editor-surface border border-editor-border rounded text-[10px] text-editor-success whitespace-nowrap z-10"
                      >
                        <RotateCcw className="w-2.5 h-2.5" /> Restore
                      </button>
                    )}
                  </span>
                  {localIndex < segment.words.length - 1 ? ' ' : ''}
                  {caretAfter && <span className="cutscript-caret" aria-hidden />}
                </span>
              );
            })}
          </p>
        </div>
      );
    },
    [
      viewSegments,
      deletedSet,
      selectedSet,
      activeWordIndex,
      hoveredWordIndex,
      focused,
      caret,
      getRangeForWord,
      restoreRange,
    ],
  );

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="flex items-center gap-2 px-4 py-2 border-b border-editor-border shrink-0">
        <span className="text-xs text-editor-text-muted flex-1">
          {words.length} words &middot; {deletedRanges.length} cuts
          <span data-seg-count={viewSegments.length} className="hidden" />
          {focused ? ' · click + drag to select · ⌫ delete' : ''}
        </span>
        {selectedWordIndices.length > 0 && (
          <button
            onClick={() => {
              const sorted = [...selectedWordIndices].sort((a, b) => a - b);
              deleteSelectedWords();
              setCaret(sorted[0] ?? caret);
              setAnchor(null);
            }}
            className="flex items-center gap-1 px-2 py-1 text-xs bg-editor-danger/20 text-editor-danger rounded hover:bg-editor-danger/30 transition-colors"
          >
            <Trash2 className="w-3 h-3" />
            Delete {selectedWordIndices.length} words
          </button>
        )}
      </div>

      <div
        ref={paneRef}
        data-transcript-editor="true"
        tabIndex={0}
        className="flex-1 min-h-0 overflow-y-auto outline-none cursor-text"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onKeyDown={handleKeyDown}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
      >
        {viewSegments.map((_, i) => (
          <div key={i}>{renderSegment(i)}</div>
        ))}
      </div>
    </div>
  );
}
