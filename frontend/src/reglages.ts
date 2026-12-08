/* Réglages retenus d'une fois sur l'autre, sur ce poste (le navigateur peut les refuser : tout marche sans). */
import { Valeurs } from "./api";

export interface Reglages {
  destination: string;
  /** La dernière app choisie, retrouvée en repassant de « Vers un format » à « Pour une app ». */
  derniereApp: string;
  cibleManuelle: string | null;
  options: Record<string, Valeurs>;
}

const CLE = "converthub.reglages";

export function lireReglages(): Partial<Reglages> {
  try {
    const brut = window.localStorage.getItem(CLE);
    const valeur = brut ? JSON.parse(brut) : {};
    return valeur && typeof valeur === "object" ? valeur : {};
  } catch {
    return {};
  }
}

export function enregistrerReglages(reglages: Reglages): void {
  try {
    window.localStorage.setItem(CLE, JSON.stringify(reglages));
  } catch {
    /* stockage indisponible : les réglages ne seront simplement pas retenus */
  }
}
