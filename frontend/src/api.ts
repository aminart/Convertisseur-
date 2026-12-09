/* Appels au serveur local (même origine : jamais d'appel vers un autre site), dans la langue de l'interface. */
import { langueCourante, t } from "./i18n";

/** fetch, avec la langue de l'interface : le serveur répond en français ou en anglais. */
const appeler = (url: string, init: RequestInit = {}): Promise<Response> =>
  fetch(url, { ...init, headers: { ...(init.headers as Record<string, string> | undefined), "Accept-Language": langueCourante() } });

export interface Choix {
  valeur: string;
  libelle: string;
}

export interface Option {
  id: string;
  libelle: string;
  type: "choix" | "case" | "nombre" | "fichier";
  defaut: string | boolean | number | null;
  aide: string;
  choix: Choix[];
  /** Pour « fichier » : extensions acceptées (un modèle, envoyé avec chaque conversion). */
  accepte: string[];
  /** Option « case » qui, cochée, rend celle-ci sans objet (elle est alors cachée). */
  masque_si: string | null;
}

export interface Cible {
  id: string;
  libelle: string;
  extension: string;
  famille: string;
  description: string;
  pour: string[];
  sources: string[];
  options: Option[];
}

export interface Destination {
  id: string;
  /** Utilisé dans « pour <nom> ». */
  nom: string;
  /** Libellé du bouton. */
  bouton: string;
  description: string;
  preferences: string[];
  tel_quel: string[];
}

export interface Catalogue {
  sources: string[];
  taille_max: number;
  cibles: Cible[];
  destinations: Destination[];
}

export interface FichierConverti {
  nom: string;
  type: string;
  taille: number;
  base64: string;
}

export interface Resultat {
  fichiers: FichierConverti[];
  rapport: string[];
  avertissements: string[];
  apercu: string | null;
  apercu_tronque: boolean;
}

export type Valeur = string | boolean | number;
export type Valeurs = Record<string, Valeur>;

/** Erreur renvoyée par le serveur : un message pour la personne, et le détail technique à part. */
export class ErreurApi extends Error {
  constructor(message: string, readonly technique: string | null = null) {
    super(message);
  }
}

async function lire<T>(reponse: Response, repli: string): Promise<T> {
  const donnees = await reponse.json().catch(() => ({}));
  if (!reponse.ok) {
    throw new ErreurApi(typeof donnees.detail === "string" ? donnees.detail : repli,
      typeof donnees.technique === "string" ? donnees.technique : null);
  }
  return donnees as T;
}

export const chargerCatalogue = async (): Promise<Catalogue> =>
  lire<Catalogue>(await appeler("/api/conversions"), t("Catalogue des conversions indisponible."));

export async function analyser(fichier: File): Promise<string[]> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  const r = await lire<{ cibles: string[] }>(await appeler("/api/analyser", { method: "POST", body: corps }), t("Analyse impossible."));
  return r.cibles;
}

/** Où va une partie du document : une section du modèle (son numéro), avec la partie au-dessus, ou nulle part. */
export type Place = number | "suite" | null;

export interface Titre {
  titre: string;
  niveau: number;
}

export interface Rangement {
  sections: Titre[];
  parties: Titre[];
  plan: Place[];
}

/** Mise au modèle par sections : les sections du modèle, les parties du document et le rangement proposé. */
export async function sectionsDe(fichier: File, cible: string, modele: File): Promise<Rangement> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  corps.append("cible", cible);
  corps.append("modele", modele);
  return lire<Rangement>(await appeler("/api/sections", { method: "POST", body: corps }), t("Sections illisibles pour {nom}.", { nom: fichier.name }));
}

/** Un modèle de la bibliothèque de l'équipe (dossier partagé de Studio Dock). */
export interface ModeleBibliotheque {
  id: string; // chemin dans la bibliothèque
  nom: string;
  groupe: string; // sous-dossier, « » à la racine
  type: "word" | "powerpoint";
  taille: number;
  modifie: number; // secondes
}

export interface Bibliotheque {
  dossier: string | null;
  disponible: boolean;
  modeles: ModeleBibliotheque[];
}

export const chargerBibliotheque = async (): Promise<Bibliotheque> =>
  lire<Bibliotheque>(await appeler("/api/bibliotheque"), t("Bibliothèque de modèles indisponible."));

/** Le fichier d'un modèle de la bibliothèque, lu à chaque fois : on a toujours sa dernière version. */
export async function fichierBibliotheque(m: ModeleBibliotheque): Promise<File> {
  const r = await appeler(`/api/bibliotheque/fichier?id=${encodeURIComponent(m.id)}`);
  if (!r.ok) await lire(r, t("Modèle illisible : {nom}", { nom: m.nom }));
  return new File([await r.blob()], m.id.split("/").pop()!, { lastModified: Math.round(m.modifie * 1000) });
}

/** Le texte d'un Word ou d'un PowerPoint produit, demandé seulement quand on ouvre son aperçu (il est lent à calculer). */
export async function apercuOffice(f: FichierConverti): Promise<{ apercu: string; apercu_tronque: boolean }> {
  const corps = new FormData();
  corps.append("fichier", blobDe(f), f.nom);
  return lire(await appeler("/api/apercu", { method: "POST", body: corps }), t("Aperçu indisponible."));
}

export async function convertir(fichier: File, cible: string, options: Valeurs, modele: File | null = null,
  plan: Place[] | null = null): Promise<Resultat> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  corps.append("cible", cible);
  corps.append("options", JSON.stringify(options));
  if (modele) corps.append("modele", modele);
  if (plan) corps.append("plan", JSON.stringify(plan));
  return lire<Resultat>(await appeler("/api/convertir", { method: "POST", body: corps }), t("Conversion impossible de {nom}.", { nom: fichier.name }));
}

function enregistrer(blob: Blob, nom: string): void {
  const url = URL.createObjectURL(blob);
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = nom;
  document.body.appendChild(lien);
  lien.click();
  lien.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function blobDe(f: FichierConverti): Blob {
  const binaire = atob(f.base64);
  const octets = new Uint8Array(binaire.length);
  for (let i = 0; i < binaire.length; i++) octets[i] = binaire.charCodeAt(i);
  return new Blob([octets], { type: f.type });
}

export const telecharger = (f: FichierConverti): void => enregistrer(blobDe(f), f.nom);

export async function telechargerTout(fichiers: FichierConverti[], nom = "conversions.zip"): Promise<void> {
  const r = await appeler("/api/archive", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fichiers: fichiers.map((f) => ({ nom: f.nom, base64: f.base64 })) }),
  });
  if (!r.ok) throw new Error(t("Archive impossible."));
  enregistrer(await r.blob(), nom);
}

export const extensionDe = (nom: string): string => {
  const i = nom.lastIndexOf(".");
  return i > 0 ? nom.slice(i).toLowerCase() : "";
};

export const taille = (octets: number): string => {
  const en = langueCourante() === "en";
  if (octets < 1024) return `${octets} ${en ? "B" : "o"}`;
  if (octets < 1024 * 1024) return `${Math.round(octets / 1024)} ${en ? "KB" : "Ko"}`;
  const mo = (octets / 1024 / 1024).toFixed(1);
  return en ? `${mo} MB` : `${mo.replace(".", ",")} Mo`;
};

/** Un fichier déposé, tel quel, au format des fichiers convertis (pour l'archive). */
export async function fichierTelQuel(fichier: File): Promise<FichierConverti> {
  const octets = new Uint8Array(await fichier.arrayBuffer());
  let binaire = "";
  for (let i = 0; i < octets.length; i += 0x8000) binaire += String.fromCharCode(...octets.subarray(i, i + 0x8000));
  return { nom: fichier.name, type: fichier.type || "application/octet-stream", taille: fichier.size, base64: btoa(binaire) };
}

export function texteDe(f: FichierConverti): string {
  const binaire = atob(f.base64);
  const octets = new Uint8Array(binaire.length);
  for (let i = 0; i < binaire.length; i++) octets[i] = binaire.charCodeAt(i);
  return new TextDecoder("utf-8").decode(octets).replace(/^\uFEFF/, "");
}
