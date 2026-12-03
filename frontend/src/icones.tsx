import React from "react";

const svg = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 2, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };

export const IconeTelecharger: React.FC = () => (
  <svg {...svg} width={16} height={16}><path d="M12 3v12M7 10l5 5 5-5M5 21h14" /></svg>
);

export const IconeCroix: React.FC = () => (
  <svg {...svg}><path d="M6 6l12 12M18 6L6 18" /></svg>
);

export const IconeDepot: React.FC = () => (
  <svg {...svg} width={24} height={24}><path d="M12 16V4M7 9l5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" /></svg>
);

/** Pastille du type de fichier : son extension, sur fond neutre. */
export const IconeFichier: React.FC<{ extension: string }> = ({ extension }) => {
  const texte = extension.replace(".", "").slice(0, 10) || "?";
  return (
    <span aria-hidden="true"
      className={`flex h-10 w-12 shrink-0 items-center justify-center overflow-hidden rounded border border-line bg-surface-3 font-mono font-bold uppercase text-ink-muted ${
        texte.length > 6 ? "text-[7px]" : texte.length > 4 ? "text-[8px]" : "text-[10px]"}`}>
      {texte}
    </span>
  );
};
