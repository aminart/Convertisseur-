import React from "react";
import {
  Bibliotheque, Catalogue, Cible, Destination, ErreurApi, FichierConverti, ModeleBibliotheque, Option, Place, Rangement,
  Resultat, Valeur, Valeurs, analyser, chargerBibliotheque, convertir, extensionDe, fichierBibliotheque, fichierTelQuel,
  sectionsDe, taille, telecharger, telechargerTout,
} from "./api";
import { Apercu, aUnApercu } from "./Apercus";
import { IconeAttention, IconeCroix, IconeDepot, IconeErreur, IconeFichier, IconeOk, IconeTelecharger } from "./icones";
import { t, tn, langueCourante } from "./i18n";
import { appliquerMemoire, oublierRangements, retenir } from "./memoire";
import { lireModeles, retenirModele } from "./modeles";
import { enregistrerReglages, lireReglages } from "./reglages";

/*
 * Deux sections avec le même déroulé : « Convertir » (toutes les conversions sauf la mise au modèle) et « Mettre au
 * modèle » (Word et PowerPoint remis dans un modèle choisi d'avance).
 *
 * 1. On choisit soit l'app de destination (chaque fichier reçoit la conversion qui lui convient pour cette app, ou
 *    reste tel quel s'il y est déjà lisible), soit directement le format d'arrivée.
 * 2. On dépose les fichiers ; chacun peut toujours recevoir une autre conversion, ou aucune.
 * 3. On convertit et on télécharge.
 */

const AUTRE = "autre";
const CHARTE = "charte";

export type Section = "convertir" | "modele";

/** Ce que voit une section : ses conversions, et les apps qui en ont besoin. */
function vueDe(complet: Catalogue, section: Section): Catalogue {
  const cibles = complet.cibles.filter((c) => c.options.some((o) => o.type === "fichier") === (section === "modele"));
  const ids = new Set(cibles.map((c) => c.id));
  const destinations = complet.destinations
    .filter((d) => (d.id === CHARTE) === (section === "modele"))
    .map((d) => ({ ...d, preferences: d.preferences.filter((p) => ids.has(p)) }));
  const sources = section === "modele" ? [...new Set(cibles.flatMap((c) => c.sources))] : complet.sources;
  return { ...complet, cibles, destinations, sources };
}

/** Mettre au modèle : la vue réduite au seul type choisi (Word ou PowerPoint). */
function seulement(vue: Catalogue, id: string): Catalogue {
  const cibles = vue.cibles.filter((c) => c.id === id);
  return { ...vue, cibles, destinations: vue.destinations.map((d) => ({ ...d, preferences: d.preferences.filter((p) => p === id) })) };
}

/** « Word » ou « PowerPoint », d'après le format du document. */
const typeDe = (c: Cible) => (c.extension === ".pptx" ? "PowerPoint" : "Word");

type Etat =
  | { etape: "attente" }
  | { etape: "en-cours" }
  | { etape: "ok"; resultat: Resultat; signature: string }
  | { etape: "erreur"; message: string; technique: string | null; signature: string };

interface Entree {
  cle: string;
  fichier: File;
  cibles: string[] | null; // null : analyse en cours
  erreurAnalyse?: string;
  choix: string; // "auto", "ignorer" ou l'identifiant d'une conversion
  etat: Etat;
  rangement?: EtatRangement; // mise au modèle par sections : où va chaque partie
}

/** Rangement d'un fichier dans les sections du modèle, pour une conversion et un modèle donnés (la clé). */
type EtatRangement =
  | { cle: string; etape: "lecture" }
  | { cle: string; etape: "ok"; donnees: Rangement; retenues: number } // retenues : corrections reprises d'une fois précédente
  | { cle: string; etape: "erreur"; message: string };

type Plan =
  | { type: "analyse" }
  | { type: "non-pris" }
  | { type: "ignore" }
  | { type: "pret" }
  | { type: "inutilisable" }
  | { type: "convertir"; cible: Cible };

let compteur = 0;

const valeursParDefaut = (cible: Cible): Valeurs =>
  Object.fromEntries(cible.options.filter((o) => o.type !== "fichier").map((o) => [o.id, o.defaut as Valeur]));
/** Une conversion qui a besoin d'un second fichier (un modèle) : son option. */
const optionFichier = (cible: Cible) => cible.options.find((o) => o.type === "fichier") ?? null;

/** Les options retenues la dernière fois, quand elles sont encore valables. */
function optionsDepart(catalogue: Catalogue, retenues: Record<string, Valeurs> | undefined): Record<string, Valeurs> {
  return Object.fromEntries(catalogue.cibles.map((c) => {
    const valeurs = valeursParDefaut(c);
    for (const o of c.options.filter((x) => x.type !== "fichier")) {
      const v = retenues?.[c.id]?.[o.id];
      const valable = o.type === "case" ? typeof v === "boolean"
        : o.type === "nombre" ? typeof v === "number" && Number.isInteger(v) && v >= 1
        : o.choix.some((ch) => ch.valeur === v);
      if (valable) valeurs[o.id] = v as Valeur;
    }
    return [c.id, valeurs];
  }));
}

type Filtre = "tous" | "echecs" | "a-faire" | "convertis" | "autres";
// Libellés en français : traduits à l'affichage
const FILTRES: [Filtre, string][] = [["tous", "Tous"], ["echecs", "Échecs"], ["a-faire", "À convertir"], ["convertis", "Convertis"], ["autres", "Non convertis"]];
/** Au-delà, la liste se filtre et les comptes rendus sont repliés. */
const LISTE_LONGUE = 5;

/** fait : conversions terminées ; noms : fichiers en cours (plusieurs à la fois). */
type Progression = { fait: number; total: number; noms: string[] };
/**
 * Conversions envoyées en même temps au serveur. Mesuré (6 gros Word mis au modèle, 4 cœurs) : 1,3 s à 1, 2 ou 3
 * à la fois. Python ne calcule que sur un cœur, envoyer plus de fichiers à la fois ne fait que prendre plus de mémoire.
 */
const SIMULTANEES = 1;

const signatureDe = (cible: Cible, options: Record<string, Valeurs>, modeles: Record<string, File | null>) => {
  const m = modeles[cible.id];
  return `${cible.id}|${JSON.stringify(options[cible.id])}|${m ? `${m.name}:${m.size}:${m.lastModified}` : ""}`;
};

export const Convertir: React.FC<{ catalogue: Catalogue; section: Section }> = ({ catalogue: complet, section }) => {
  const modele = section === "modele";
  const vue = React.useMemo(() => vueDe(complet, section), [complet, section]);
  const retenus = React.useMemo(lireReglages, []);
  // Mettre au modèle : Word ou PowerPoint, un seul à la fois
  const [typeModele, setTypeModele] = React.useState<string>(() =>
    vue.cibles.some((c) => c.id === retenus.typeModele) ? retenus.typeModele! : vue.cibles[0]?.id ?? "");
  const catalogue = React.useMemo(() => (modele ? seulement(vue, typeModele) : vue), [vue, modele, typeModele]);
  const px = modele ? "modele-" : ""; // les deux sections restent montées : des id distincts
  const [entrees, setEntrees] = React.useState<Entree[]>([]);
  const [destinationId, setDestinationId] = React.useState<string>(() => modele ? CHARTE :
    retenus.destination === AUTRE || catalogue.destinations.some((d) => d.id === retenus.destination)
      ? retenus.destination! : catalogue.destinations[0]?.id ?? AUTRE);
  const [derniereApp, setDerniereApp] = React.useState<string | null>(() =>
    [retenus.derniereApp, retenus.destination].find((id) => catalogue.destinations.some((d) => d.id === id))
    ?? catalogue.destinations[0]?.id ?? null);
  const choisirDestination = (id: string) => {
    setDestinationId(id);
    if (id !== AUTRE) setDerniereApp(id);
  };
  const [cibleManuelle, setCibleManuelle] = React.useState<string | null>(() =>
    catalogue.cibles.some((c) => c.id === retenus.cibleManuelle) ? retenus.cibleManuelle! : null);
  const [options, setOptions] = React.useState(() => optionsDepart(vue, retenus.options));
  // Modèles choisis pour cette session (un fichier ne se retient pas d'une visite à l'autre)
  const [modeles, setModeles] = React.useState<Record<string, File | null>>({});
  React.useEffect(() => {
    let actif = true;
    lireModeles().then((lus) => { if (actif) setModeles((m) => ({ ...lus, ...m })); });
    return () => { actif = false; };
  }, []);
  // Bibliothèque de l'équipe : les modèles qui en viennent sont relus au démarrage (dernière version du partage)
  const [biblio, setBiblio] = React.useState<Bibliotheque | null>(null);
  const [depuisBiblio, setDepuisBiblio] = React.useState<Record<string, string>>(() => ({ ...(retenus.bibliotheque ?? {}) }));
  const changerModele = (cible: string, fichier: File | null, idBiblio?: string) => {
    setModeles((m) => ({ ...m, [cible]: fichier }));
    void retenirModele(cible, fichier);
    setDepuisBiblio((d) => {
      const suite = { ...d };
      if (idBiblio) suite[cible] = idBiblio;
      else delete suite[cible];
      enregistrerReglages({ bibliotheque: suite });
      return suite;
    });
  };
  React.useEffect(() => {
    if (!modele) return;
    let actif = true;
    chargerBibliotheque().then((b) => {
      if (!actif) return;
      setBiblio(b);
      for (const [cible, id] of Object.entries(retenus.bibliotheque ?? {})) {
        const m = b.modeles.find((x) => x.id === id);
        if (m) fichierBibliotheque(m).then((f) => { if (actif) { setModeles((x) => ({ ...x, [cible]: f })); void retenirModele(cible, f); } })
          .catch(() => { /* la copie retenue sur le poste reste utilisée */ });
      }
    }).catch(() => { if (actif) setBiblio(null); });
    return () => { actif = false; };
  }, [modele, retenus]);
  const manqueModele = (c: Cible) => optionFichier(c) !== null && !modeles[c.id];
  const parSections = (c: Cible) => Boolean(options[c.id]?.sections) && !manqueModele(c);
  const cleRangement = (c: Cible) => {
    const m = modeles[c.id];
    return `${c.id}|${m ? `${m.name}:${m.size}:${m.lastModified}` : ""}|${langueCourante()}`;
  };
  const [filtre, setFiltre] = React.useState<Filtre>("tous");
  const [retrait, setRetrait] = React.useState<{ avant: Entree[]; message: string } | null>(null);
  const [progression, setProgression] = React.useState<Progression | null>(null);
  const [erreurArchive, setErreurArchive] = React.useState<string | null>(null);
  const enCours = progression !== null;

  React.useEffect(() => {
    enregistrerReglages(modele ? { options, typeModele } : { destination: destinationId, derniereApp: derniereApp ?? "", cibleManuelle, options });
  }, [modele, destinationId, derniereApp, cibleManuelle, options, typeModele]);

  const parId = React.useMemo(() => new Map(catalogue.cibles.map((c) => [c.id, c])), [catalogue]);
  const destination: Destination | null = catalogue.destinations.find((d) => d.id === destinationId) ?? null;

  const modifier = (cle: string, maj: Partial<Entree>) =>
    setEntrees((liste) => liste.map((e) => (e.cle === cle ? { ...e, ...maj } : e)));

  const ajouter = (fichiers: FileList | File[]) => {
    const nouvelles: Entree[] = Array.from(fichiers).map((fichier) => ({
      cle: `f${++compteur}`, fichier, cibles: null, choix: "auto", etat: { etape: "attente" },
    }));
    if (!nouvelles.length) return;
    // Mettre au modèle : rien que des documents de l'autre type, et aucun du type choisi déjà là → on bascule
    if (modele) {
      const typeDuFichier = (f: File) => vue.cibles.find((c) => c.sources.includes(extensionDe(f.name)))?.id;
      const types = new Set(nouvelles.map((e) => typeDuFichier(e.fichier)));
      const autre = [...types][0];
      if (types.size === 1 && autre && autre !== typeModele && !entrees.some((e) => typeDuFichier(e.fichier) === typeModele)) {
        setTypeModele(autre);
      }
    }
    setEntrees((liste) => [...liste, ...nouvelles]);
    for (const e of nouvelles) {
      if (!vue.sources.includes(extensionDe(e.fichier.name))) {
        modifier(e.cle, { cibles: [] });
        continue;
      }
      analyser(e.fichier)
        .then((cibles) => modifier(e.cle, { cibles: cibles.filter((id) => vue.cibles.some((c) => c.id === id)) }))
        .catch((err) => modifier(e.cle, { cibles: [], erreurAnalyse: err instanceof Error ? err.message : String(err) }));
    }
  };

  // « Vers un format » : le format choisi, ou à défaut celui qui convient au plus de fichiers
  const analysees = entrees.filter((e) => e.cibles !== null);
  const compte = (id: string) => analysees.filter((e) => e.cibles!.includes(id)).length;
  const disponibles = catalogue.cibles.filter((c) => compte(c.id) > 0);
  const cibleAutre: Cible | null =
    (cibleManuelle && (compte(cibleManuelle) > 0 || !analysees.length) ? parId.get(cibleManuelle) : null)
    ?? [...disponibles].sort((a, b) => compte(b.id) - compte(a.id))[0] ?? null;

  const planDe = (e: Entree): Plan => {
    if (e.cibles === null) return { type: "analyse" };
    const ext = extensionDe(e.fichier.name);
    if (e.choix === "ignorer") return { type: "ignore" };
    if (e.choix !== "auto" && e.cibles.includes(e.choix)) return { type: "convertir", cible: parId.get(e.choix)! };
    if (destination) {
      if (destination.tel_quel.includes(ext)) return { type: "pret" };
      if (!e.cibles.length) return { type: "non-pris" };
      const id = destination.preferences.find((p) => e.cibles!.includes(p));
      return id ? { type: "convertir", cible: parId.get(id)! } : { type: "inutilisable" };
    }
    if (!e.cibles.length) return { type: "non-pris" };
    return cibleAutre && e.cibles.includes(cibleAutre.id) ? { type: "convertir", cible: cibleAutre } : { type: "inutilisable" };
  };

  /** Correction du rangement à la main : appliquée et retenue pour ce modèle. */
  const placer = (cle: string, plan: Plan, rangement: EtatRangement | null, i: number, place: Place) => {
    if (rangement?.etape !== "ok" || plan.type !== "convertir") return;
    const modele = modeles[plan.cible.id];
    if (modele) retenir(modele.name, rangement.donnees, i, place);
    modifier(cle, { rangement: { ...rangement, donnees: { ...rangement.donnees, plan: rangement.donnees.plan.map((x, j) => (j === i ? place : x)) } } });
  };
  /** Oublie les corrections retenues pour le modèle, et redemande le rangement proposé par l'app. */
  const oublier = (c: Cible) => {
    const modele = modeles[c.id];
    if (!modele) return;
    oublierRangements(modele.name);
    setEntrees((liste) => liste.map((x) => (x.rangement?.cle === cleRangement(c) ? { ...x, rangement: undefined } : x)));
  };

  // Rangement par sections : lu pour chaque fichier, de nouveau si la conversion ou le modèle change
  React.useEffect(() => {
    for (const e of entrees) {
      const p = planDe(e);
      if (p.type !== "convertir" || !parSections(p.cible) || p.cible.extension === "") continue;
      const cle = cleRangement(p.cible);
      if (e.rangement?.cle === cle) continue;
      const poser = (rangement: EtatRangement) => setEntrees((liste) => liste.map((x) =>
        x.cle === e.cle && (x.rangement?.cle === cle || rangement.etape === "lecture") ? { ...x, rangement } : x));
      poser({ cle, etape: "lecture" });
      const modele = modeles[p.cible.id]!;
      sectionsDe(e.fichier, p.cible.id, modele)
        .then((donnees) => poser({ cle, etape: "ok", ...appliquerMemoire(modele.name, donnees) }))
        .catch((err) => poser({ cle, etape: "erreur", message: err instanceof Error ? err.message : String(err) }));
    }
  });

  const lignes = entrees.map((e) => {
    const plan = planDe(e);
    const rangement = plan.type === "convertir" && parSections(plan.cible) && e.rangement?.cle === cleRangement(plan.cible)
      ? e.rangement : null;
    const attendRangement = plan.type === "convertir" && parSections(plan.cible) && rangement?.etape !== "ok";
    const placeDe = rangement?.etape === "ok" ? rangement.donnees.plan : null;
    const signature = plan.type === "convertir" ? signatureDe(plan.cible, options, modeles) + (placeDe ? JSON.stringify(placeDe) : "") : null;
    const fait = e.etat.etape === "ok" || e.etat.etape === "erreur";
    const perime = fait && (e.etat as { signature: string }).signature !== signature;
    const groupe: Filtre = e.etat.etape === "erreur" && !perime ? "echecs"
      : e.etat.etape === "ok" && !perime ? "convertis"
      : plan.type === "convertir" || plan.type === "analyse" ? "a-faire" : "autres";
    return { entree: e, plan, signature, perime, groupe, rangement, attendRangement, placeDe };
  });
  const longue = entrees.length > LISTE_LONGUE;
  const filtreActif: Filtre = longue ? filtre : "tous";
  const visibles = lignes.filter((l) => filtreActif === "tous" || l.groupe === filtreActif);
  const nombre = (f: Filtre) => (f === "tous" ? lignes.length : lignes.filter((l) => l.groupe === f).length);

  // Retirer des fichiers se rattrape pendant quelques secondes
  const retirer = (cles: string[] | null) => {
    const partants = cles ? entrees.filter((e) => cles.includes(e.cle)) : entrees;
    if (!partants.length) return;
    setRetrait({ avant: entrees, message: partants.length > 1 ? t("{n} fichiers retirés", { n: partants.length }) : t("{nom} retiré", { nom: partants[0].fichier.name }) });
    setEntrees((liste) => liste.filter((e) => !partants.includes(e)));
  };
  const annulerRetrait = () => {
    if (!retrait) return;
    const avant = retrait.avant;
    setEntrees((liste) => [...avant, ...liste.filter((e) => !avant.some((a) => a.cle === e.cle))]);
    setRetrait(null);
  };
  React.useEffect(() => {
    if (!retrait) return;
    const minuteur = window.setTimeout(() => setRetrait(null), 10_000);
    return () => window.clearTimeout(minuteur);
  }, [retrait]);

  // Les conversions sont déterministes : un échec avec les mêmes réglages échouerait de nouveau, on ne le relance pas
  const aConvertir = lignes.filter((l) => l.plan.type === "convertir" && !manqueModele(l.plan.cible) && !l.attendRangement
    && (l.entree.etat.etape === "attente" || l.perime));
  const ciblesUtilisees = [...new Map(lignes.flatMap((l) => (l.plan.type === "convertir" ? [[l.plan.cible.id, l.plan.cible]] as const : []))).values()];
  // Sans fichier encore : les conversions de l'app choisie qui demandent un modèle (il se choisit d'avance)
  const ciblesAvecOptions = (ciblesUtilisees.length ? ciblesUtilisees
    : destination ? destination.preferences.map((id) => parId.get(id)!).filter((c) => c && optionFichier(c))
    : cibleAutre ? [cibleAutre] : [])
    .filter((c) => c.options.length);
  const analyseEnCours = entrees.some((e) => e.cibles === null);

  const convertis = lignes.filter((l) => l.entree.etat.etape === "ok" && !l.perime);
  const fichiersConvertis = convertis.flatMap((l) => (l.entree.etat as { resultat: Resultat }).resultat.fichiers);
  const prets = destination ? lignes.filter((l) => l.plan.type === "pret") : [];
  const bilan = {
    convertis: convertis.length,
    echecs: lignes.filter((l) => l.entree.etat.etape === "erreur" && !l.perime).length,
    prets: prets.length,
    nonPris: lignes.filter((l) => l.plan.type === "non-pris").length,
    inutiles: lignes.filter((l) => l.plan.type === "inutilisable").length,
    aRefaire: lignes.filter((l) => l.perime && l.plan.type === "convertir").length,
  };

  const lancer = async () => {
    const travail = aConvertir.map((l) => ({ cle: l.entree.cle, fichier: l.entree.fichier, cible: (l.plan as { cible: Cible }).cible,
      signature: l.signature!, places: l.placeDe }));
    if (!travail.length) return;
    setErreurArchive(null);
    // Plusieurs fichiers à la fois, dans l'ordre de la liste ; chaque résultat s'affiche dès qu'il arrive
    let suivant = 0;
    let fait = 0;
    const enCoursNoms: string[] = [];
    const avancer = () => setProgression({ fait, total: travail.length, noms: [...enCoursNoms] });
    avancer();
    const ouvrier = async () => {
      while (suivant < travail.length) {
        const tache = travail[suivant++];
        enCoursNoms.push(tache.fichier.name);
        avancer();
        modifier(tache.cle, { etat: { etape: "en-cours" } });
        try {
          const resultat = await convertir(tache.fichier, tache.cible.id, options[tache.cible.id], modeles[tache.cible.id] ?? null, tache.places);
          modifier(tache.cle, { etat: { etape: "ok", resultat, signature: tache.signature } });
        } catch (err) {
          modifier(tache.cle, { etat: { etape: "erreur", signature: tache.signature,
            message: err instanceof Error ? err.message : String(err), technique: err instanceof ErreurApi ? err.technique : null } });
        }
        enCoursNoms.splice(enCoursNoms.indexOf(tache.fichier.name), 1);
        fait++;
        avancer();
      }
    };
    await Promise.all(Array.from({ length: Math.min(SIMULTANEES, travail.length) }, ouvrier));
    setProgression(null);
  };

  const archiver = async () => {
    setErreurArchive(null);
    try {
      const originaux = await Promise.all(prets.map((l) => fichierTelQuel(l.entree.fichier)));
      await telechargerTout([...fichiersConvertis, ...originaux], destination ? `pour-${destination.id}.zip` : "conversions.zip");
    } catch (err) {
      setErreurArchive(err instanceof Error ? err.message : t("Archive impossible."));
    }
  };
  // Résultats obtenus avec d'autres réglages (autre app, autre format, options changées) : signalés une seule fois
  const anciens = lignes.filter((l) => l.entree.etat.etape === "ok" && l.perime);
  const anciensARefaire = anciens.filter((l) => l.plan.type === "convertir").length;
  const archivable = fichiersConvertis.length > 0 && fichiersConvertis.length + prets.length > 1;

  const changerOption = (cible: Cible, id: string, valeur: Valeur) =>
    setOptions((o) => ({ ...o, [cible.id]: { ...o[cible.id], [id]: valeur } }));

  const libelleBouton = enCours ? t("Conversion… {fait}/{total}", { fait: progression!.fait, total: progression!.total })
    : aConvertir.length ? tn(aConvertir.length, "Convertir le fichier", "Convertir {n} fichiers")
    : bilan.convertis ? t("Tout est converti") : t("Convertir");
  const actions = (
    <Actions libelle={libelleBouton} desactive={!aConvertir.length || enCours || analyseEnCours} onConvertir={lancer}
      progression={progression} archivable={archivable && !enCours} onArchiver={archiver}
      nomArchive={destination && !modele ? t("Tout télécharger pour {nom} (.zip)", { nom: destination.nom }) : t("Tout télécharger (.zip)")}
      fichiers={modele ? fichiersConvertis : undefined} />
  );

  const filtrer = (f: Filtre) => {
    setFiltre(f);
    document.getElementById(`${px}filtre-fichiers`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const viseeCourte = destination ? t("Pour {nom}", { nom: destination.nom })
    : cibleAutre ? t("En {format} ({extension})", { format: cibleAutre.libelle, extension: cibleAutre.extension }) : t("Format à choisir");
  // Convertir : options, conversion, ou à vide le mini-guide. Mettre au modèle : la conversion, une fois les fichiers là.
  const colonneDroite = !modele || entrees.length > 0;
  const champsOptions = (c: Cible) => c.options.filter((o) => !(o.masque_si && options[c.id]?.[o.masque_si])).map((o) => (
    o.type === "fichier"
      ? <ChampModele key={o.id} cible={c} option={o} fichier={modeles[c.id] ?? null} onChange={(f, id) => changerModele(c.id, f, id)}
          bibliotheque={biblio} idBiblio={depuisBiblio[c.id]} />
      : <ChampOption key={o.id} cible={c} option={o} valeur={options[c.id][o.id]} onChange={(v) => changerOption(c, o.id, v)} />
  ));

  return (
    <>
      <div className="nn-page-head">
        <div>
          <h1 className="nn-page-title">{modele ? t("Mettre au modèle") : t("Convertir des fichiers")}</h1>
          <p className="nn-page-subtitle">{modele ? t("Vos Word et PowerPoint dans le modèle de l'entreprise.") : t("Pour les apps de la suite, ou vers le format de votre choix.")}</p>
        </div>
      </div>

      {modele ? (
        <section aria-labelledby="titre-modeles" className="nn-card flex flex-col gap-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Etape n={1} id="titre-modeles">{t("Votre modèle")}</Etape>
            <div className="nn-segmented h-9" role="group" aria-label={t("Type de document")}>
              {vue.cibles.map((c) => (
                <button key={c.id} type="button" className="px-4 text-sm" aria-pressed={c.id === typeModele} disabled={enCours}
                  onClick={() => setTypeModele(c.id)}>
                  {typeDe(c)}
                </button>
              ))}
            </div>
          </div>
          {catalogue.cibles.map((c) => (
            <fieldset key={c.id} aria-label={c.libelle} className="m-0 flex min-w-0 max-w-2xl flex-col gap-4 p-0" disabled={enCours}>
              {champsOptions(c)}
            </fieldset>
          ))}
        </section>
      ) : (
      <section aria-labelledby="titre-destination" className="nn-card flex flex-col gap-4 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Etape n={1} id="titre-destination">{t("Pour quoi faire ?")}</Etape>
          <ChoixMode format={!destination} desactive={enCours}
            onChoisir={(format) => choisirDestination(format ? AUTRE : derniereApp ?? catalogue.destinations[0]?.id ?? AUTRE)} />
        </div>
        {destination || destinationId !== AUTRE ? (
          <>
            <ChoixDestination destinations={catalogue.destinations} choisie={destinationId} onChoisir={choisirDestination} desactive={enCours} />
          </>
        ) : (
          <ChoixFormat cibles={analysees.length ? disponibles : catalogue.cibles} choisie={cibleAutre?.id ?? null}
            compte={analysees.length > 1 ? compte : null} total={analysees.length}
            onChoisir={setCibleManuelle} desactive={enCours} />
        )}
      </section>
      )}

      <div className={`grid items-start gap-6 ${colonneDroite ? "lg:grid-cols-[minmax(0,1fr)_340px]" : ""} ${entrees.length ? "pb-28 lg:pb-0" : ""}`}>
        <section aria-labelledby={`${px}titre-fichiers`} className="nn-card flex flex-col gap-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <Etape n={2} id={`${px}titre-fichiers`}>{modele ? t("Vos documents") : t("Vos fichiers")}</Etape>
              {!modele && <span className="nn-chip" title={t("Choisi à l'étape 1")}>{viseeCourte}</span>}
            </div>
            {entrees.length > 0 && (
              <button type="button" className="text-sm text-accent underline-offset-2 hover:underline disabled:opacity-50"
                onClick={() => retirer(null)} disabled={enCours}>
                {t("Tout retirer")}
              </button>
            )}
          </div>
          <Depot accept={catalogue.sources.join(",")} compact={entrees.length > 0} onFichiers={ajouter}
            aide={modele ? (catalogue.cibles[0]?.extension === ".pptx" ? t("PowerPoint (.pptx)") : t("Word (.docx)")) : t("{n} Mo max par fichier", { n: Math.round(catalogue.taille_max / 1024 / 1024) })} />
          {anciens.length > 0 && (
            <p role="status" className="m-0 flex gap-2 rounded border border-line bg-surface-2 px-3 py-2.5 text-[13px] text-ink-body">
              <span className="mt-px shrink-0 text-ink-muted"><IconeAttention /></span>
              <span>
                {tn(anciens.length, "{n} résultat date des réglages précédents (hors .zip).", "{n} résultats datent des réglages précédents (hors .zip).")}
                {anciensARefaire > 0 && ` ${t("« Convertir » les refait.")}`}
              </span>
            </p>
          )}
          {longue && (
            <div className="nn-segmented h-auto max-w-full flex-wrap self-start" role="group" aria-label={t("Afficher")} id={`${px}filtre-fichiers`}>
              {FILTRES.map(([f, libelle]) => (
                <button key={f} type="button" className="h-7 px-2.5" aria-pressed={filtreActif === f} onClick={() => setFiltre(f)}>
                  {t(libelle)} <span className="text-ink-subtle">{nombre(f)}</span>
                </button>
              ))}
            </div>
          )}
          {entrees.length > 0 && (
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {visibles.map(({ entree, plan, perime, rangement }) => (
                <LigneFichier key={entree.cle} entree={entree} plan={plan} perime={perime} destination={destination} parId={parId}
                  manqueModele={plan.type === "convertir" && manqueModele(plan.cible)} sansChoix={modele}
                  desactive={enCours} onChoix={(choix) => modifier(entree.cle, { choix })}
                  onRetirer={() => retirer([entree.cle])} rangement={rangement}
                  onPlace={(i, place) => placer(entree.cle, plan, rangement, i, place)}
                  onOublier={() => plan.type === "convertir" && oublier(plan.cible)} />
              ))}
              {!visibles.length && <li className="py-6 text-center text-sm text-ink-muted">{t("Aucun fichier dans « {filtre} ».", { filtre: t(FILTRES.find(([f]) => f === filtreActif)![1]) })}</li>}
            </ul>
          )}
        </section>

        {colonneDroite && (
          <aside aria-label={entrees.length ? t("Options et conversion") : t("Comment ça marche")} className="flex flex-col gap-4 lg:sticky lg:top-20">
            {!entrees.length && !ciblesAvecOptions.length && !modele && <Guide />}
            {!modele && ciblesAvecOptions.map((c) => (
              <fieldset key={c.id} className="nn-card m-0 flex flex-col gap-4 p-5" disabled={enCours}>
                <legend className="float-left mb-1 w-full p-0 text-sm font-bold text-ink">{t("Options · {format}", { format: c.libelle })}</legend>
                {champsOptions(c)}
              </fieldset>
            ))}

            {entrees.length > 0 && (
              <section aria-labelledby={`${px}titre-convertir`} className="nn-card hidden flex-col gap-3 p-5 lg:flex">
                <Etape n={3} id={`${px}titre-convertir`}>{modele ? t("Mettre au modèle") : t("Convertir")}</Etape>
                <Bilan {...bilan} destination={destination} cibleAutre={cibleAutre} onFiltre={longue ? filtrer : undefined} modele={modele} />
                {actions}
              </section>
            )}
            {erreurArchive && <Alerte>{erreurArchive}</Alerte>}
          </aside>
        )}
      </div>

      {retrait && (
        <div role="status" className={`fixed left-1/2 z-20 flex -translate-x-1/2 items-center gap-4 rounded-lg border border-line bg-surface px-4 py-3 text-sm text-ink shadow-lg ${entrees.length ? "bottom-36 lg:bottom-6" : "bottom-6"}`}>
          <span>{retrait.message}</span>
          <button type="button" className="font-medium text-accent underline-offset-2 hover:underline" onClick={annulerRetrait}>{t("Annuler")}</button>
        </div>
      )}

      {entrees.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-10 flex flex-col gap-2 border-t border-line bg-surface px-4 py-3 shadow-lg lg:hidden">
          <Bilan {...bilan} destination={destination} cibleAutre={cibleAutre} onFiltre={longue ? filtrer : undefined} modele={modele} />
          {actions}
        </div>
      )}
    </>
  );
};

/* ---------- Choix de l'app et du format ---------- */

/** Titre d'une étape, avec son numéro. */
const Etape: React.FC<{ n: number; id: string; children: React.ReactNode }> = ({ n, id, children }) => (
  <h2 id={id} className="m-0 flex items-center gap-2.5 text-[17px] font-bold text-ink">
    <span aria-hidden="true" className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-softer text-[13px] font-bold text-accent">{n}</span>
    <span><span className="sr-only">{t("Étape {n} : ", { n })}</span>{children}</span>
  </h2>
);

/** Les étapes, en bref : sur l'écran vide de Convertir (traduites à l'affichage). */
export const GUIDE = ["Choisissez l'app ou le format", "Ajoutez vos fichiers", "Convertissez et téléchargez"];

const Guide: React.FC = () => (
  <section aria-labelledby="titre-guide" className="nn-card flex flex-col gap-3 p-5">
    <h2 id="titre-guide" className="m-0 text-sm font-bold text-ink">{t("Comment ça marche")}</h2>
    <ol className="m-0 flex list-none flex-col gap-2.5 p-0">
      {GUIDE.map((titre, i) => (
        <li key={titre} className="flex items-center gap-2.5 text-sm text-ink">
          <span aria-hidden="true" className="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent-softer text-[12px] font-bold text-accent">{i + 1}</span>
          {t(titre)}
        </li>
      ))}
    </ol>
  </section>
);

/** Groupe de boutons exclusifs : un seul arrêt de tabulation, flèches pour changer (comme des boutons radio). */
function useFleches(valeurs: string[], choisie: string, onChoisir: (v: string) => void) {
  const refs = React.useRef<(HTMLButtonElement | null)[]>([]);
  const onKeyDown = (e: React.KeyboardEvent, i: number) => {
    const pas = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!pas) return;
    e.preventDefault();
    const j = (i + pas + valeurs.length) % valeurs.length;
    onChoisir(valeurs[j]);
    refs.current[j]?.focus();
  };
  const props = (v: string, i: number) => ({
    ref: (el: HTMLButtonElement | null) => { refs.current[i] = el; },
    role: "radio" as const, "aria-checked": v === choisie, tabIndex: v === choisie ? 0 : -1,
    onKeyDown: (e: React.KeyboardEvent) => onKeyDown(e, i), onClick: () => onChoisir(v),
  });
  return props;
}

const ChoixMode: React.FC<{ format: boolean; desactive: boolean; onChoisir: (format: boolean) => void }> = ({ format, desactive, onChoisir }) => (
  <div className="nn-segmented h-9" role="group" aria-label={t("Choisir par app ou par format")}>
    {([[false, t("Pour une app")], [true, t("Vers un format")]] as const).map(([v, libelle]) => (
      <button key={libelle} type="button" className="px-3 text-sm" aria-pressed={v === format} disabled={desactive} onClick={() => onChoisir(v)}>
        {libelle}
      </button>
    ))}
  </div>
);

const ChoixDestination: React.FC<{ destinations: Destination[]; choisie: string; desactive: boolean; onChoisir: (id: string) => void }> = ({ destinations, choisie, desactive, onChoisir }) => {
  const props = useFleches(destinations.map((d) => d.id), choisie, onChoisir);
  return (
    <div role="radiogroup" aria-labelledby="titre-destination" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {destinations.map((d, i) => (
        <button key={d.id} type="button" disabled={desactive} title={d.description} {...props(d.id, i)}
          className={`rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors disabled:cursor-not-allowed ${
            d.id === choisie ? "border-accent bg-accent-softer text-ink ring-1 ring-accent" : "border-line bg-surface text-ink-body hover:border-line-strong hover:bg-surface-2"
          }`}>
          {d.bouton || d.nom}
        </button>
      ))}
    </div>
  );
};

const ChoixFormat: React.FC<{ cibles: Cible[]; choisie: string | null; compte: ((id: string) => number) | null; total: number; desactive: boolean; onChoisir: (id: string) => void }> = ({ cibles, choisie, compte, total, desactive, onChoisir }) => {
  const familles = [...new Set(cibles.map((c) => c.famille))];
  const c = cibles.find((x) => x.id === choisie);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="format-arrivee" className="text-sm font-medium text-ink">{t("Format d'arrivée")}</label>
      <select id="format-arrivee" className="nn-input max-w-md" value={choisie ?? ""} disabled={desactive || !cibles.length}
        onChange={(e) => onChoisir(e.target.value)} title={c?.description}>
        {!cibles.length && <option value="">{t("Aucun format possible pour ces fichiers")}</option>}
        {cibles.length > 0 && !choisie && <option value="" disabled>{t("Choisissez un format…")}</option>}
        {familles.map((f) => (
          <optgroup key={f} label={f}>
            {cibles.filter((x) => x.famille === f).map((x) => (
              <option key={x.id} value={x.id}>
                {x.libelle} ({x.extension}){compte ? ` · ${t("{n}/{total} fichiers", { n: compte(x.id), total })}` : ""}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
};

const ChampOption: React.FC<{ cible: Cible; option: Option; valeur: Valeur; onChange: (v: Valeur) => void }> = ({ cible, option, valeur, onChange }) => {
  const id = `option-${cible.id}-${option.id}`;
  if (option.type === "nombre") return <ChampNombre id={id} option={option} valeur={Number(valeur)} onChange={onChange} />;
  if (option.type === "case") {
    return (
      <label className="nn-check" htmlFor={id}>
        <input id={id} type="checkbox" checked={Boolean(valeur)} onChange={(e) => onChange(e.target.checked)} />
        <span className="flex flex-col">
          <span className="text-ink">{option.libelle}</span>
          {option.aide && <span className="text-[13px] text-ink-muted">{option.aide}</span>}
        </span>
      </label>
    );
  }
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink">{option.libelle}</label>
      <select id={id} className="nn-input" value={String(valeur)} onChange={(e) => onChange(e.target.value)}
        aria-describedby={option.aide ? `${id}-aide` : undefined}>
        {option.choix.map((c) => <option key={c.valeur} value={c.valeur}>{c.libelle}</option>)}
      </select>
      {option.aide && <span id={`${id}-aide`} className="text-[13px] text-ink-muted">{option.aide}</span>}
    </div>
  );
};

/** Un nombre entier à partir de 1 ; le champ peut être vide le temps de la saisie (la dernière valeur valable reste). */
const ChampNombre: React.FC<{ id: string; option: Option; valeur: number; onChange: (v: number) => void }> = ({ id, option, valeur, onChange }) => {
  const [saisie, setSaisie] = React.useState(String(valeur));
  React.useEffect(() => setSaisie(String(valeur)), [valeur]);
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium text-ink">{option.libelle}</label>
      <input id={id} type="number" min={1} step={1} inputMode="numeric" className="nn-input w-28" value={saisie}
        aria-describedby={option.aide ? `${id}-aide` : undefined}
        onChange={(e) => {
          setSaisie(e.target.value);
          const n = Number(e.target.value);
          if (e.target.value !== "" && Number.isInteger(n) && n >= 1) onChange(n);
        }}
        onBlur={() => setSaisie(String(valeur))} />
      {option.aide && <span id={`${id}-aide`} className="text-[13px] text-ink-muted">{option.aide}</span>}
    </div>
  );
};

/** Le modèle (second fichier) d'une conversion : choisi une fois, utilisé pour tous les fichiers. */
const ChampModele: React.FC<{
  cible: Cible; option: Option; fichier: File | null; onChange: (f: File | null, idBiblio?: string) => void;
  bibliotheque: Bibliotheque | null; idBiblio: string | undefined;
}> = ({ cible, option, fichier, onChange, bibliotheque, idBiblio }) => {
  const id = `option-${cible.id}-${option.id}`;
  const champ = React.useRef<HTMLInputElement>(null);
  const [lecture, setLecture] = React.useState<{ etape: "attente" | "lecture" } | { etape: "erreur"; message: string }>({ etape: "attente" });
  const proposes = (bibliotheque?.modeles ?? []).filter((m) => option.accepte.includes(extensionDe(m.id)));
  const groupes = [...new Set(proposes.map((m) => m.groupe))];
  const prendre = (m: ModeleBibliotheque) => {
    setLecture({ etape: "lecture" });
    fichierBibliotheque(m)
      .then((f) => { onChange(f, m.id); setLecture({ etape: "attente" }); })
      .catch((e: Error) => setLecture({ etape: "erreur", message: e.message }));
  };
  return (
    <div className="flex flex-col gap-1.5">
      <span id={`${id}-titre`} className="text-sm font-medium text-ink">{option.libelle}</span>
      {fichier ? (
        <div className="flex items-center gap-2 rounded border border-line bg-surface px-3 py-2">
          <IconeFichier extension={extensionDe(fichier.name)} />
          <span className="min-w-0 flex-1 truncate text-sm text-ink" title={fichier.name}>{fichier.name}</span>
          {idBiblio && <span className="nn-chip shrink-0" title={idBiblio}>{t("Bibliothèque")}</span>}
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" onClick={() => champ.current?.click()}>
            {t("Changer")}
          </button>
          <button type="button" className="text-sm text-ink-muted underline-offset-2 hover:underline" onClick={() => onChange(null)}
            aria-label={t("Oublier le modèle {nom}", { nom: fichier.name })}>
            {t("Oublier")}
          </button>
        </div>
      ) : (
        <button type="button" className="nn-btn nn-btn-secondary" aria-describedby={`${id}-titre ${id}-aide`} onClick={() => champ.current?.click()}>
          {t("Choisir le modèle")}
        </button>
      )}
      <input ref={champ} id={id} type="file" accept={option.accepte.join(",")} className="hidden" aria-labelledby={`${id}-titre`}
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onChange(f); e.target.value = ""; }} />
      {proposes.length > 0 && (
        <select className="nn-input" value="" disabled={lecture.etape === "lecture"} aria-label={t("Modèles de l'équipe")}
          onChange={(e) => { const m = proposes.find((x) => x.id === e.target.value); if (m) prendre(m); }}>
          <option value="" disabled>{lecture.etape === "lecture" ? t("Lecture du modèle…") : t("Ou prendre un modèle de l'équipe…")}</option>
          {groupes.map((g) => (
            <optgroup key={g} label={g ? g.replace(/\//g, " › ") : t("Modèles de l'équipe")}>
              {proposes.filter((m) => m.groupe === g).map((m) => <option key={m.id} value={m.id}>{m.nom}</option>)}
            </optgroup>
          ))}
        </select>
      )}
      {bibliotheque?.dossier && !bibliotheque.disponible && (
        <span className="text-[13px] text-ink-muted" title={bibliotheque.dossier}>{t("Bibliothèque de l'équipe inaccessible (dossier partagé non connecté).")}</span>
      )}
      {lecture.etape === "erreur" && <span role="alert" className="text-[13px] text-danger-text">{lecture.message}</span>}
      {option.aide && <span id={`${id}-aide`} className="text-[13px] text-ink-muted">{option.aide}</span>}
    </div>
  );
};

/* ---------- Action, progression et bilan ---------- */

const Actions: React.FC<{
  libelle: string; desactive: boolean; onConvertir: () => void; progression: Progression | null;
  archivable: boolean; nomArchive: string; onArchiver: () => void;
  /** Mettre au modèle : les fichiers produits, à télécharger juste sous le bouton. */
  fichiers?: FichierConverti[];
}> = ({ libelle, desactive, onConvertir, progression, archivable, nomArchive, onArchiver, fichiers }) => (
  <div className="flex flex-col gap-2">
    {/* Annoncé aux lecteurs d'écran : quel fichier, et où on en est */}
    <p className="m-0 min-w-0 truncate text-[13px] text-ink-muted empty:hidden" aria-live="polite">
      {progression?.noms.length ? t("En cours : {noms}", { noms: progression.noms.join(", ") }) : ""}
    </p>
    {progression && (
      <div role="progressbar" aria-label={t("Progression de la conversion")} aria-valuemin={0} aria-valuemax={progression.total}
        aria-valuenow={progression.fait} aria-valuetext={tn(progression.fait, "{n} fichier sur {total}", "{n} fichiers sur {total}", { total: progression.total })}
        className="h-1.5 overflow-hidden rounded-full bg-surface-3">
        <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${Math.max(4, (progression.fait / progression.total) * 100)}%` }} />
      </div>
    )}
    <div className="flex flex-col gap-2">
      {/* Tout est converti : le téléchargement devient l'action principale */}
      {!(desactive && archivable && !progression) && (
        <button type="button" className="nn-btn nn-btn-primary w-full justify-center" onClick={onConvertir} disabled={desactive}
          aria-busy={progression !== null}>
          {progression && <Roue />}{libelle}
        </button>
      )}
      {archivable && (
        <button type="button" className={`nn-btn w-full justify-center ${desactive && !progression ? "nn-btn-primary" : "nn-btn-secondary"}`} onClick={onArchiver}>
          <IconeTelecharger /> {nomArchive}
        </button>
      )}
    </div>
    {fichiers && fichiers.length > 0 && (
      <ul aria-label={t("Fichiers prêts")} className="m-0 flex max-h-48 list-none flex-col gap-1.5 overflow-auto border-t border-line p-0 pt-3 lg:max-h-none">
        {fichiers.map((f, i) => (
          <li key={`${f.nom}-${i}`} className="flex items-center gap-2">
            <IconeFichier extension={extensionDe(f.nom)} />
            <span className="min-w-0 flex-1 truncate text-[13px] text-ink" title={f.nom}>{f.nom}</span>
            <button type="button" className="nn-btn nn-btn-soft shrink-0 px-2.5" onClick={() => telecharger(f)}
              aria-label={t("Télécharger {nom}", { nom: f.nom })} title={t("Télécharger {nom}", { nom: f.nom })}>
              <IconeTelecharger />
            </button>
          </li>
        ))}
      </ul>
    )}
  </div>
);

/** Roue de chargement, pendant la conversion. */
const Roue: React.FC = () => (
  <svg aria-hidden="true" width={16} height={16} viewBox="0 0 24 24" fill="none" className="mr-2 animate-spin">
    <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.3" strokeWidth="3" />
    <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
  </svg>
);

const Bilan: React.FC<{
  convertis: number; echecs: number; prets: number; nonPris: number; inutiles: number; aRefaire: number;
  destination: Destination | null; cibleAutre: Cible | null; onFiltre?: (f: Filtre) => void; modele?: boolean;
}> = ({ convertis, echecs, prets, nonPris, inutiles, aRefaire, destination, cibleAutre, onFiltre, modele }) => {
  // Avec une longue liste, chaque pastille affiche les fichiers concernés
  const pastille = (cle: string, classe: string, texte: string, filtre: Filtre) => onFiltre
    ? <button key={cle} type="button" className={`nn-chip ${classe} cursor-pointer hover:underline`} onClick={() => onFiltre(filtre)}
        title={t("Afficher ces fichiers")}>{texte}</button>
    : <span key={cle} className={`nn-chip ${classe}`}>{texte}</span>;
  const morceaux: React.ReactNode[] = [];
  if (convertis) morceaux.push(pastille("c", "nn-chip-success", tn(convertis, "{n} converti", "{n} convertis"), "convertis"));
  if (echecs) morceaux.push(pastille("e", "nn-chip-danger", tn(echecs, "{n} échec", "{n} échecs"), "echecs"));
  if (aRefaire) morceaux.push(pastille("r", "nn-chip-warning", tn(aRefaire, "{n} à refaire", "{n} à refaire"), "a-faire"));
  if (prets) morceaux.push(pastille("p", "", destination ? tn(prets, "{n} déjà prêt pour {nom}", "{n} déjà prêts pour {nom}", { nom: destination.nom })
    : tn(prets, "{n} déjà prêt", "{n} déjà prêts"), "autres"));
  if (inutiles) morceaux.push(pastille("i", "", modele ? tn(inutiles, "{n} document de l'autre type", "{n} documents de l'autre type")
    : destination
    ? tn(inutiles, "{n} fichier pas utile pour {nom}", "{n} fichiers pas utiles pour {nom}", { nom: destination.nom })
    : tn(inutiles, "{n} fichier qui ne se convertit pas en {format}", "{n} fichiers qui ne se convertissent pas en {format}",
      { format: cibleAutre?.libelle ?? t("ce format") }), "autres"));
  if (nonPris) morceaux.push(pastille("n", "", tn(nonPris, "{n} format non pris en charge", "{n} formats non pris en charge"), "autres"));
  return morceaux.length ? <p aria-live="polite" className="m-0 flex flex-wrap gap-1.5">{morceaux}</p> : null;
};

/* ---------- Dépôt de fichiers ---------- */

const Depot: React.FC<{ accept: string; compact: boolean; aide: string; onFichiers: (f: FileList) => void }> = ({ accept, compact, aide, onFichiers }) => {
  const champ = React.useRef<HTMLInputElement>(null);
  const [survol, setSurvol] = React.useState(false);
  // Sur un écran tactile, on ne glisse pas de fichiers : on les choisit
  const tactile = React.useMemo(() => window.matchMedia?.("(pointer: coarse)").matches ?? false, []);
  const deposer = (e: React.DragEvent) => {
    e.preventDefault();
    setSurvol(false);
    if (e.dataTransfer.files.length) onFichiers(e.dataTransfer.files);
  };
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setSurvol(true); }}
      onDragLeave={() => setSurvol(false)}
      onDrop={deposer}
      className={`flex items-center rounded-lg border-2 border-dashed transition-colors ${
        survol ? "border-accent bg-accent-softer" : "border-line-dashed bg-surface-2"
      } ${compact ? "flex-row flex-wrap gap-3 px-4 py-3" : "flex-col gap-3 px-6 py-10 text-center"}`}
    >
      <span className={`text-accent ${compact ? "" : "rounded-full bg-accent-soft p-3"}`}><IconeDepot /></span>
      <div className={`flex flex-col gap-1 ${compact ? "flex-1" : ""}`}>
        <span className="text-sm font-medium text-ink">
          {tactile ? (compact ? t("Ajoutez d'autres fichiers") : t("Ajoutez vos fichiers"))
            : compact ? t("Déposez d'autres fichiers ici") : t("Glissez vos fichiers ici")}
        </span>
        {!compact && (
          <span className="text-[13px] text-ink-muted">{aide}</span>
        )}
      </div>
      <button type="button" className="nn-btn nn-btn-secondary" onClick={() => champ.current?.click()}>
        {t("Choisir des fichiers")}
      </button>
      <input ref={champ} type="file" multiple accept={accept} className="hidden"
        onChange={(e) => { if (e.target.files) onFichiers(e.target.files); e.target.value = ""; }} />
    </div>
  );
};

/* ---------- Un fichier déposé, ce qui lui arrivera, et son résultat ---------- */

const LigneFichier: React.FC<{
  entree: Entree; plan: Plan; perime: boolean; destination: Destination | null; parId: Map<string, Cible>;
  manqueModele: boolean; sansChoix: boolean; desactive: boolean; onChoix: (choix: string) => void; onRetirer: () => void;
  rangement: EtatRangement | null; onPlace: (partie: number, place: Place) => void; onOublier: () => void;
}> = ({ entree, plan, perime, destination, parId, manqueModele, sansChoix, desactive, onChoix, onRetirer, rangement, onPlace, onOublier }) => {
  const { fichier, cibles, etat } = entree;
  const ext = extensionDe(fichier.name);
  const pourQui = destination ? destination.nom : null;

  let statut: React.ReactNode;
  if (plan.type === "analyse") statut = <span className="text-ink-muted">{t("Analyse…")}</span>;
  else if (entree.erreurAnalyse) statut = <span className="text-danger-text">{entree.erreurAnalyse}</span>;
  else if (plan.type === "non-pris") statut = <span className="text-warning-text">{t("Format non pris en charge")}</span>;
  else if (plan.type === "pret") statut = <span className="nn-chip">{t("Déjà prêt pour {nom} : gardé tel quel", { nom: pourQui ?? "" })}</span>;
  else if (plan.type === "ignore") statut = <span className="text-ink-subtle">{t("Ne sera pas converti")}</span>;
  else if (plan.type === "inutilisable" && sansChoix) {
    const autre = extensionDe(entree.fichier.name) === ".pptx" ? "PowerPoint" : "Word";
    statut = <span className="text-ink-subtle">{t("C'est un {type} : choisissez « {type} » à l'étape 1", { type: autre })}</span>;
  }
  else if (plan.type === "inutilisable") statut = <span className="text-ink-subtle">{pourQui ? t("Pas utile pour {nom} : choisissez une conversion", { nom: pourQui }) : t("Ne se convertit pas dans ce format")}</span>;
  else if (etat.etape === "en-cours") statut = <span className="text-accent">{t("Conversion en {format}…", { format: plan.cible.libelle })}</span>;
  else if (manqueModele && (etat.etape === "attente" || perime)) statut = <span className="text-warning-text">{t("Choisissez d'abord le modèle")}</span>;
  else if (perime) statut = <span className="nn-chip nn-chip-warning">{t("Réglages modifiés : à refaire")}</span>;
  else if (etat.etape === "ok") statut = <span className="nn-chip nn-chip-success">{t("Converti en {format}", { format: plan.cible.libelle })}</span>;
  else if (etat.etape === "erreur") statut = <span className="nn-chip nn-chip-danger">{t("Échec")}</span>;
  else statut = <span className="text-ink-body">→ {plan.cible.libelle} <span className="font-mono text-ink-subtle">{plan.cible.extension}</span></span>;

  const automatique = entree.choix === "auto";
  return (
    <li className="flex flex-col gap-3 rounded-lg border border-line bg-surface px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <IconeFichier extension={ext} />
        <div className="flex min-w-0 flex-1 basis-48 flex-col gap-0.5">
          <span className="truncate text-sm font-medium text-ink" title={fichier.name}>{fichier.name}</span>
          <span className="flex flex-wrap items-center gap-1 text-[13px]">
            <span className="text-ink-subtle">{taille(fichier.size)} · </span>{statut}
          </span>
        </div>
        {cibles && cibles.length > 0 && !sansChoix && (
          <select className="nn-input w-auto max-w-[220px] py-1 text-[13px]" value={automatique ? "auto" : entree.choix} disabled={desactive}
            aria-label={t("Conversion de {nom}", { nom: fichier.name })} onChange={(e) => onChoix(e.target.value)}>
            <option value="auto">{pourQui ? t("Automatique pour {nom}", { nom: pourQui }) : t("Format choisi à l’étape 1")}</option>
            {cibles.map((id) => parId.get(id)).filter(Boolean).map((c) => (
              <option key={c!.id} value={c!.id}>{c!.libelle} ({c!.extension})</option>
            ))}
            <option value="ignorer">{t("Ne pas convertir")}</option>
          </select>
        )}
        <button type="button" className="nn-icon-btn" onClick={onRetirer} disabled={desactive}
          aria-label={t("Retirer {nom}", { nom: fichier.name })} title={t("Retirer")}>
          <IconeCroix />
        </button>
      </div>
      {rangement && <RangementFichier rangement={rangement} desactive={desactive} onPlace={onPlace} onOublier={onOublier} />}
      {etat.etape === "erreur" && !perime && <ErreurFichier message={etat.message} technique={etat.technique} />}
      {etat.etape === "ok" && <Sortie resultat={etat.resultat} perime={perime} />}
    </li>
  );
};

/** Où va chaque partie du document : proposé d'après les titres, modifiable avant la conversion. */
const RangementFichier: React.FC<{
  rangement: EtatRangement; desactive: boolean; onPlace: (partie: number, place: Place) => void; onOublier: () => void;
}> = ({ rangement, desactive, onPlace, onOublier }) => {
  const [ouvert, setOuvert] = React.useState(true);
  if (rangement.etape === "lecture") return <p className="m-0 text-[13px] text-ink-muted">{t("Lecture des sections…")}</p>;
  if (rangement.etape === "erreur") return <ErreurFichier message={rangement.message} technique={null} />;
  const { sections, parties, plan } = rangement.donnees;
  if (!sections.length) {
    return <p className="m-0 text-[13px] text-warning-text">{t("Le modèle n'a pas de sections (titres ou sections PowerPoint) : rien ne sera rangé.")}</p>;
  }
  // Section effective de chaque partie (« avec la partie au-dessus » prend celle d'avant)
  const effectives: (number | null)[] = [];
  plan.forEach((p) => effectives.push(p === "suite" ? (effectives[effectives.length - 1] ?? null) : p));
  const rangees = effectives.filter((x) => x !== null).length;
  const valeur = (p: Place) => (p === null ? "ignorer" : String(p));
  return (
    <div className="flex flex-col gap-2 border-t border-line pt-3">
      <div className="flex flex-wrap items-center gap-2 text-[13px]">
        <span className="text-ink-body">{tn(rangees, "{n} partie rangée sur {total}", "{n} parties rangées sur {total}", { total: parties.length })}</span>
        {rangees < parties.length && <span className="nn-chip nn-chip-warning">{tn(parties.length - rangees, "{n} laissée de côté", "{n} laissées de côté")}</span>}
        <button type="button" className="text-accent underline-offset-2 hover:underline" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}>
          {ouvert ? t("Masquer le rangement") : t("Vérifier le rangement")}
        </button>
      </div>
      {rangement.retenues > 0 && (
        <p className="m-0 flex flex-wrap items-center gap-2 text-[13px] text-ink-muted">
          {tn(rangement.retenues, "{n} correction reprise de vos fois précédentes avec ce modèle.",
            "{n} corrections reprises de vos fois précédentes avec ce modèle.")}
          <button type="button" className="text-accent underline-offset-2 hover:underline" disabled={desactive} onClick={onOublier}>
            {t("Oublier mes corrections")}
          </button>
        </p>
      )}
      {ouvert && (
        <table className="w-full border-collapse text-left text-[13px]">
          <thead>
            <tr className="text-ink-muted">
              <th scope="col" className="py-1 pr-3 font-medium">{t("Partie du document")}</th>
              <th scope="col" className="py-1 font-medium">{t("Va dans")}</th>
            </tr>
          </thead>
          <tbody>
            {parties.map((partie, i) => (
              <tr key={i} className="border-t border-line align-middle">
                <th scope="row" className={`py-1.5 pr-3 font-normal ${effectives[i] === null ? "text-ink-subtle line-through" : "text-ink"}`}
                  style={{ paddingLeft: `${(Math.min(partie.niveau, 4) - 1) * 16}px` }}>
                  {partie.titre}
                </th>
                <td className="py-1.5">
                  <select className="nn-input w-full max-w-[260px] py-1 text-[13px]" value={valeur(plan[i])} disabled={desactive}
                    aria-label={t("Section pour « {titre} »", { titre: partie.titre })}
                    onChange={(e) => onPlace(i, e.target.value === "ignorer" ? null : e.target.value === "suite" ? "suite" : Number(e.target.value))}>
                    {sections.map((s, j) => <option key={j} value={j}>{"\u00a0".repeat((Math.min(s.niveau, 4) - 1) * 2)}{s.titre}</option>)}
                    <option value="suite" disabled={i === 0}>{t("Avec la partie au-dessus")}</option>
                    <option value="ignorer">{t("Laisser de côté")}</option>
                  </select>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
};

const ErreurFichier: React.FC<{ message: string; technique: string | null }> = ({ message, technique }) => (
  <div role="alert" className="flex gap-2 rounded border border-danger bg-danger-soft px-3 py-2.5 text-sm text-danger-text">
    <span className="mt-0.5 shrink-0"><IconeErreur /></span>
    <div className="flex min-w-0 flex-col gap-1">
      <span>{message}</span>
      {technique && (
        <details className="text-[13px]">
          <summary className="cursor-pointer select-none">{t("Détails techniques")}</summary>
          <code className="mt-1 block whitespace-pre-wrap break-words font-mono text-[12px]">{technique}</code>
        </details>
      )}
    </div>
  </div>
);

const Sortie: React.FC<{ resultat: Resultat; perime: boolean }> = ({ resultat, perime }) => {
  const [ouvert, setOuvert] = React.useState(false);
  const [detail, setDetail] = React.useState(false);
  // Le fichier d'abord ; le compte rendu et l'aperçu sur demande
  const replie = !detail;
  const remarques = resultat.avertissements.length;
  return (
    <div className={`flex flex-col gap-2 border-t border-line pt-3 ${perime ? "opacity-80" : ""}`}>
      {perime && <span className="text-[12px] font-medium uppercase tracking-wide text-ink-subtle">{t("Résultat précédent")}</span>}
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {resultat.fichiers.map((f: FichierConverti) => (
          <li key={f.nom} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-ink-body" title={f.nom}>{f.nom}</span>
            <span className="text-[13px] text-ink-subtle">{taille(f.taille)}</span>
            <button type="button" className="nn-btn nn-btn-soft" onClick={() => telecharger(f)}>
              <IconeTelecharger /> {t("Télécharger")}
            </button>
          </li>
        ))}
      </ul>
      {replie && (resultat.rapport.length > 0 || resultat.avertissements.length > 0 || aUnApercu(resultat)) && (
        <div>
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" onClick={() => setDetail(true)}>
            {t("Voir le détail")}
          </button>
          {remarques > 0 && <span className="nn-chip nn-chip-warning ml-2">{tn(remarques, "{n} remarque", "{n} remarques")}</span>}
        </div>
      )}
      {!replie && resultat.rapport.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-[13px] text-ink-muted">
          {resultat.rapport.map((ligne, i) => (
            <li key={i} className="flex gap-2"><span className="mt-px shrink-0 text-success"><IconeOk /></span>{ligne}</li>
          ))}
        </ul>
      )}
      {!replie && resultat.avertissements.length > 0 && (
        <div className="flex gap-2 rounded border border-warning-line bg-warning-soft px-3 py-2.5 text-[13px] text-warning-text">
          <span className="mt-px shrink-0"><IconeAttention /></span>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {resultat.avertissements.map((ligne, i) => <li key={i}>{ligne}</li>)}
          </ul>
        </div>
      )}
      {!replie && aUnApercu(resultat) && (
        <div>
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}>
            {ouvert ? t("Masquer l'aperçu") : t("Voir l'aperçu")}
          </button>
          {ouvert && <Apercu resultat={resultat} />}
        </div>
      )}
    </div>
  );
};

export const Alerte: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p role="alert" className="m-0 rounded border border-danger bg-danger-soft px-4 py-3 text-sm text-danger-text">{children}</p>
);
