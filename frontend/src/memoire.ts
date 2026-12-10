/*
 * Corrections du rangement par sections, retenues pour chaque modèle (par son nom de fichier), sur ce poste :
 * « telle partie du document va dans telle section ». Elles reprennent la main sur la proposition de l'app la fois
 * suivante, pour une partie au titre semblable. Rien ne quitte le poste.
 */
import type { Place, Rangement } from "./api";

const CLE = "converthub.rangements";
const MAX_MODELES = 50;
const MAX_PARTIES = 300;

/** Où va une partie : le titre de la section, « suite » (avec la partie au-dessus) ou null (laissée de côté). */
type Choix = string | "suite" | null;
type Memoire = Record<string, Record<string, Choix>>;

/** Titre comparable : sans numéro de tête, accents, casse ni espaces en trop. */
export const normaliser = (titre: string): string =>
  titre.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
    .replace(/^\s*(?:\d+(?:\.\d+)*[.)]?|[ivxlc]+[.)]|[a-z][.)])\s+/, "").replace(/\s+/g, " ").trim();

/** « Diapositive 3 » n'a de sens que dans son document : pas retenu. */
const generique = (titre: string) => /^(?:diapositive|slide) \d+$/i.test(titre.trim());

function lire(): Memoire {
  try {
    const brut = window.localStorage.getItem(CLE);
    const m = brut ? JSON.parse(brut) : {};
    return m && typeof m === "object" && !Array.isArray(m) ? m : {};
  } catch {
    return {};
  }
}

function ecrire(m: Memoire): void {
  try {
    window.localStorage.setItem(CLE, JSON.stringify(m));
  } catch {
    /* stockage plein ou bloqué : rien n'est retenu */
  }
}

/** Le rangement proposé, avec les corrections retenues pour ce modèle ; retenues : combien ont été reprises. */
export function appliquerMemoire(modele: string, donnees: Rangement): { donnees: Rangement; retenues: number } {
  const choix = lire()[modele];
  if (!choix) return { donnees, retenues: 0 };
  const sections = donnees.sections.map((s) => normaliser(s.titre));
  let retenues = 0;
  const plan = donnees.parties.map((partie, i): Place => {
    const proposee = donnees.plan[i];
    const cle = normaliser(partie.titre);
    if (generique(partie.titre) || !(cle in choix)) return proposee;
    const c = choix[cle];
    let place: Place | undefined;
    if (c === null) place = null;
    else if (c === "suite") place = i > 0 ? "suite" : undefined;
    else {
      const j = sections.indexOf(normaliser(c));
      place = j >= 0 ? j : undefined;
    }
    if (place === undefined) return proposee;
    if (place !== proposee) retenues++;
    return place;
  });
  return { donnees: { ...donnees, plan }, retenues };
}

/** Retient le choix fait à la main pour une partie. */
export function retenir(modele: string, donnees: Rangement, partie: number, place: Place): void {
  const titre = donnees.parties[partie]?.titre;
  if (!titre || generique(titre)) return;
  const m = lire();
  const choix = { ...(m[modele] ?? {}) };
  delete choix[normaliser(titre)];
  choix[normaliser(titre)] = place === null ? null : place === "suite" ? "suite" : donnees.sections[place]?.titre ?? null;
  const cles = Object.keys(choix);
  for (const vieille of cles.slice(0, Math.max(0, cles.length - MAX_PARTIES))) delete choix[vieille];
  delete m[modele];
  m[modele] = choix; // le plus récent en dernier
  const modeles = Object.keys(m);
  for (const vieux of modeles.slice(0, Math.max(0, modeles.length - MAX_MODELES))) delete m[vieux];
  ecrire(m);
}

export function oublierRangements(modele: string): void {
  const m = lire();
  delete m[modele];
  ecrire(m);
}
