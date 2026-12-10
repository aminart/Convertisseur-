/*
 * Modèles (.dotx, .potx…) retenus d'une visite à l'autre, dans le navigateur de ce poste (IndexedDB) : ils ne
 * partent nulle part. Le navigateur peut refuser ce stockage (navigation privée…) : tout marche sans, il faut
 * seulement rechoisir le modèle.
 */
const BASE = "converthub";
const MAGASIN = "modeles";

function ouvrir(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const demande = window.indexedDB.open(BASE, 1);
    demande.onupgradeneeded = () => demande.result.createObjectStore(MAGASIN);
    demande.onsuccess = () => resolve(demande.result);
    demande.onerror = () => reject(demande.error);
  });
}

async function transaction<T>(mode: IDBTransactionMode, agir: (magasin: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const base = await ouvrir();
  try {
    return await new Promise<T>((resolve, reject) => {
      const demande = agir(base.transaction(MAGASIN, mode).objectStore(MAGASIN));
      demande.onsuccess = () => resolve(demande.result);
      demande.onerror = () => reject(demande.error);
    });
  } finally {
    base.close();
  }
}

/** Les modèles retenus, par conversion (« docx-modele » → fichier). */
export async function lireModeles(): Promise<Record<string, File>> {
  try {
    const cles = await transaction("readonly", (m) => m.getAllKeys());
    const valeurs = await transaction("readonly", (m) => m.getAll());
    const lus: Record<string, File> = {};
    cles.forEach((cle, i) => {
      if (typeof cle === "string" && valeurs[i] instanceof File) lus[cle] = valeurs[i];
    });
    return lus;
  } catch {
    return {};
  }
}

/** Retient le modèle d'une conversion, ou l'oublie (null). */
export async function retenirModele(cible: string, fichier: File | null): Promise<void> {
  try {
    if (fichier) await transaction("readwrite", (m) => m.put(fichier, cible));
    else await transaction("readwrite", (m) => m.delete(cible));
  } catch {
    /* stockage indisponible : le modèle ne sera simplement pas retenu */
  }
}
