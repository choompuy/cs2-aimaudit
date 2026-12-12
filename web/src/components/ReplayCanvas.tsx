import { useEffect, useRef } from "react";

type Helpers = {
  el: (tag: string, className?: string, text?: string | null) => HTMLElement;
  btn: (className: string, text: string | null, title: string, callback: () => void) => HTMLButtonElement;
  mixHex: (a: string, b: string, ratio: number) => string;
  rgba: (hex: string, alpha: number) => string;
};

declare global {
  interface Window { __aimauditReplayHelpers?: Helpers }
}

// @ts-ignore — this is the existing vanilla-JS renderer shared with Streamlit.
import replayRenderer from "../../../ui/roundrep.js";

const helpers: Helpers = {
  el: (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  },
  btn: (className, text, title, callback) => {
    const button = document.createElement("button");
    button.className = className;
    if (text != null) button.textContent = text;
    button.type = "button";
    if (title) { button.title = title; button.setAttribute("aria-label", title); }
    button.addEventListener("click", callback);
    return button;
  },
  mixHex: (a, b, ratio) => {
    const rgb = (value: string) => {
      const hex = Number.parseInt(value.replace("#", ""), 16);
      return [(hex >> 16) & 255, (hex >> 8) & 255, hex & 255];
    };
    const left = rgb(a), right = rgb(b);
    return `#${left.map((value, index) => Math.round(value * ratio + right[index] * (1 - ratio)).toString(16).padStart(2, "0")).join("")}`;
  },
  rgba: (hex, alpha) => {
    const value = hex?.replace("#", "") ?? "";
    if (!/^[0-9a-f]{6}$/i.test(value)) return "transparent";
    const n = Number.parseInt(value, 16);
    return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
  },
};

export function ReplayCanvas({ payload, onRound }: { payload: Record<string, unknown>; onRound: (round: number) => void }) {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = root.current;
    if (!element) return;
    window.__aimauditReplayHelpers = helpers;
    // The legacy renderer owns the canvas DOM and returns a complete disposer.
    const cleanup = replayRenderer({
      data: payload,
      parentElement: element,
      setTriggerValue: (field: string, value: number) => {
        if (field === "rnd") onRound(Number(value));
      },
    });
    return () => {
      cleanup();
      delete window.__aimauditReplayHelpers;
    };
  }, [payload, onRound]);
  return <div ref={root} className="replay-canvas-root" />;
}
