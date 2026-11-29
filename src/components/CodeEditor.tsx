import { useMemo, useRef } from "react";
import { highlightPython } from "./highlight";

interface Props {
  value: string;
  onChange: (v: string) => void;
  onRun?: () => void;
  placeholder?: string;
  minHeight?: number;
  filename?: string;
}

export function CodeEditor({
  value,
  onChange,
  onRun,
  placeholder,
  minHeight = 350,
  filename = "solution.py",
}: Props) {
  const preRef = useRef<HTMLPreElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);
  const lines = useMemo(() => value.split("\n").length, [value]);
  const chars = value.length;
  const highlighted = useMemo(() => highlightPython(value + (value.endsWith("\n") ? " " : "")), [value]);

  const sync = (el: HTMLTextAreaElement) => {
    if (preRef.current) {
      preRef.current.scrollTop = el.scrollTop;
      preRef.current.scrollLeft = el.scrollLeft;
    }
    if (gutterRef.current) gutterRef.current.scrollTop = el.scrollTop;
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    const ta = e.currentTarget;
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      onRun?.();
      return;
    }
    if (e.key === "Tab") {
      e.preventDefault();
      const start = ta.selectionStart;
      const end = ta.selectionEnd;
      const next = value.slice(0, start) + "    " + value.slice(end);
      onChange(next);
      requestAnimationFrame(() => {
        ta.selectionStart = ta.selectionEnd = start + 4;
      });
      return;
    }
    if (e.key === "Enter") {
      const start = ta.selectionStart;
      const before = value.slice(0, start);
      const lineStart = before.lastIndexOf("\n") + 1;
      const line = before.slice(lineStart);
      const indent = (line.match(/^\s*/) ?? [""])[0];
      const extra = line.trimEnd().endsWith(":") ? "    " : "";
      e.preventDefault();
      const insert = "\n" + indent + extra;
      const next = before + insert + value.slice(ta.selectionEnd);
      onChange(next);
      requestAnimationFrame(() => {
        ta.selectionStart = ta.selectionEnd = start + insert.length;
      });
    }
  };

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800/80 bg-[#131127] shadow-[0_18px_40px_-14px_rgba(30,17,67,0.32)]">
      {/* VeriFlow macOS dark code header bar */}
      <div className="flex items-center justify-between border-b border-white/8 bg-[#191633] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-[#FF5F56]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#FFBD2E]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#27C93F]" />
          <span className="ml-2 font-mono text-[11.5px] font-medium text-slate-300">{filename}</span>
        </div>
        <div className="font-mono text-[11px] text-slate-400">
          {lines} {lines === 1 ? "line" : "lines"} · {chars} chars
        </div>
      </div>

      <div className="relative flex font-mono text-[13px] leading-6" style={{ minHeight }}>
        <div
          ref={gutterRef}
          className="select-none overflow-hidden border-r border-white/6 bg-[#0f0d21] px-3 py-3 text-right text-slate-500"
          aria-hidden
        >
          {Array.from({ length: lines }, (_, i) => (
            <div key={i}>{i + 1}</div>
          ))}
        </div>
        <div className="relative flex-1">
          <pre
            ref={preRef}
            aria-hidden
            className="pointer-events-none absolute inset-0 m-0 overflow-hidden whitespace-pre px-4 py-3 text-slate-100"
          >
            {value ? highlighted : <span className="text-slate-500">{placeholder}</span>}
          </pre>
          <textarea
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onScroll={(e) => sync(e.currentTarget)}
            onKeyDown={onKeyDown}
            spellCheck={false}
            autoCapitalize="off"
            autoCorrect="off"
            className="absolute inset-0 h-full w-full resize-none overflow-auto whitespace-pre bg-transparent px-4 py-3 text-transparent caret-violet-400 outline-none selection:bg-violet-500/35"
            style={{ minHeight }}
          />
        </div>
      </div>
    </div>
  );
}

export function CodeBlock({
  code,
  className = "",
  filename = "optimized.py",
}: {
  code: string;
  className?: string;
  filename?: string;
}) {
  const nodes = useMemo(() => highlightPython(code), [code]);
  const lines = code.split("\n").length;
  return (
    <div
      className={`overflow-hidden rounded-2xl border border-slate-800/80 bg-[#131127] font-mono text-[12.5px] leading-6 shadow-md ${className}`}
    >
      <div className="flex items-center justify-between border-b border-white/8 bg-[#191633] px-4 py-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-[#FF5F56]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#FFBD2E]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#27C93F]" />
          <span className="ml-2 font-mono text-[11px] text-slate-300">{filename}</span>
        </div>
        <span className="font-mono text-[11px] text-slate-400">{lines} lines</span>
      </div>
      <div className="flex overflow-auto">
        <div className="select-none border-r border-white/6 bg-[#0f0d21] px-3 py-3 text-right text-slate-500" aria-hidden>
          {Array.from({ length: lines }, (_, i) => (
            <div key={i}>{i + 1}</div>
          ))}
        </div>
        <pre className="m-0 flex-1 whitespace-pre px-4 py-3 text-slate-100">{nodes}</pre>
      </div>
    </div>
  );
}
