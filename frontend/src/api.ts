/* Appels au serveur local (même origine : jamais d'appel vers un autre site). */

export interface Choix {
  valeur: string;
  libelle: string;
}

export interface Option {
  id: string;
  libelle: string;
  type: "choix" | "case";
  defaut: string | boolean;
  aide: string;
  choix: Choix[];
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

export interface Catalogue {
  sources: string[];
  taille_max: number;
  cibles: Cible[];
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
  apercu: string | null;
  apercu_tronque: boolean;
}

export type Valeurs = Record<string, string | boolean>;

async function lire<T>(reponse: Response, repli: string): Promise<T> {
  const donnees = await reponse.json().catch(() => ({}));
  if (!reponse.ok) {
    throw new Error(typeof donnees.detail === "string" ? donnees.detail : repli);
  }
  return donnees as T;
}

export const chargerCatalogue = async (): Promise<Catalogue> =>
  lire<Catalogue>(await fetch("/api/conversions"), "Catalogue des conversions indisponible.");

export async function analyser(fichier: File): Promise<string[]> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  const r = await lire<{ cibles: string[] }>(await fetch("/api/analyser", { method: "POST", body: corps }), "Analyse impossible.");
  return r.cibles;
}

export async function convertir(fichier: File, cible: string, options: Valeurs): Promise<Resultat> {
  const corps = new FormData();
  corps.append("fichier", fichier);
  corps.append("cible", cible);
  corps.append("options", JSON.stringify(options));
  return lire<Resultat>(await fetch("/api/convertir", { method: "POST", body: corps }), `Conversion impossible de ${fichier.name}.`);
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

export async function telechargerTout(fichiers: FichierConverti[]): Promise<void> {
  const r = await fetch("/api/archive", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fichiers: fichiers.map((f) => ({ nom: f.nom, base64: f.base64 })) }),
  });
  if (!r.ok) throw new Error("Archive impossible.");
  enregistrer(await r.blob(), "conversions.zip");
}

export const extensionDe = (nom: string): string => {
  const i = nom.lastIndexOf(".");
  return i > 0 ? nom.slice(i).toLowerCase() : "";
};

export const taille = (octets: number): string =>
  octets < 1024 ? `${octets} o` : octets < 1024 * 1024 ? `${Math.round(octets / 1024)} Ko` : `${(octets / 1024 / 1024).toFixed(1).replace(".", ",")} Mo`;
