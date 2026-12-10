/* Réglages retenus d'une fois sur l'autre, sur ce poste (le navigateur peut les refuser : tout marche sans). */
import { Valeurs } from "./api";

export interface Reglages {
  destination: string;
  /** La dernière app choisie, retrouvée en repassant de « Vers un format » à « Pour une app ». */
  derniereApp: string;
  cibleManuelle: string | null;
  options: Record<string, Valeurs>;
  /** Modèle pris dans la bibliothèque de l'équipe, par conversion : relu au démarrage pour avoir sa dernière version. */
  bibliotheque: Record<string, string>;
  /** Mettre au modèle : Word ou PowerPoint (l'identifiant de la conversion). */
  typeModele: string;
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

/** Enregistre ces réglages, en gardant les autres (chaque section n'écrit que les siens). */
export function enregistrerReglages(reglages: Partial<Reglages>): void {
  try {
    const avant = lireReglages();
    const options = { ...(avant.options ?? {}), ...(reglages.options ?? {}) };
    window.localStorage.setItem(CLE, JSON.stringify({ ...avant, ...reglages, options }));
  } catch {
    /* stockage indisponible : les réglages ne seront simplement pas retenus */
  }
}
