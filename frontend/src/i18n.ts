/*
 * Langue de l'interface : français ou anglais. Le texte français sert de clé ; en.json donne l'anglais
 * (tests/test_traduction.py vérifie que chaque texte passé à t() ou tn() y figure).
 * Au premier lancement, la langue du navigateur (français, sinon anglais) ; ensuite le choix retenu sur ce poste.
 * Le serveur reçoit la langue (en-tête Accept-Language) et traduit le catalogue, les erreurs et les comptes rendus.
 */
import React from "react";
import EN from "./en.json";

export type Langue = "fr" | "en";

const CLE = "converthub.langue";
const anglais: Record<string, string> = EN;

function depart(): Langue {
  try {
    const retenue = window.localStorage.getItem(CLE);
    if (retenue === "fr" || retenue === "en") return retenue;
  } catch {
    /* stockage indisponible : langue du navigateur */
  }
  const navigateur = (navigator.languages?.[0] ?? navigator.language ?? "fr").toLowerCase();
  return navigateur.startsWith("fr") ? "fr" : "en";
}

let courante: Langue = depart();
document.documentElement.lang = courante;
const abonnes = new Set<() => void>();

export const langueCourante = (): Langue => courante;

export function changerLangue(langue: Langue): void {
  if (langue === courante) return;
  courante = langue;
  document.documentElement.lang = langue;
  try {
    window.localStorage.setItem(CLE, langue);
  } catch {
    /* le choix ne sera simplement pas retenu */
  }
  abonnes.forEach((f) => f());
}

/** La langue courante ; le composant se redessine quand elle change. */
export function useLangue(): Langue {
  return React.useSyncExternalStore((f) => { abonnes.add(f); return () => abonnes.delete(f); }, langueCourante);
}

type Variables = Record<string, string | number>;

/** Le texte dans la langue courante ; {nom} est remplacé par variables.nom. */
export function t(francais: string, variables?: Variables): string {
  const texte = courante === "en" ? (anglais[francais] ?? francais) : francais;
  return variables ? texte.replace(/\{(\w+)\}/g, (m, nom: string) => (nom in variables ? String(variables[nom]) : m)) : texte;
}

/** Singulier ou pluriel selon n (en français 0 et 1 au singulier, en anglais seul 1) ; {n} vaut n. */
export function tn(n: number, un: string, plusieurs: string, variables?: Variables): string {
  const singulier = courante === "en" ? n === 1 : n <= 1;
  return t(singulier ? un : plusieurs, { n, ...variables });
}
