import React from "react";
import {
  Catalogue, Cible, Destination, ErreurApi, FichierConverti, Option, Resultat, Valeur, Valeurs,
  analyser, convertir, extensionDe, fichierTelQuel, taille, telecharger, telechargerTout,
} from "./api";
import { Apercu, aUnApercu } from "./Apercus";
import { IconeAttention, IconeCroix, IconeDepot, IconeErreur, IconeFichier, IconeOk, IconeTelecharger } from "./icones";
import { enregistrerReglages, lireReglages } from "./reglages";

/*
 * On choisit d'abord l'app de destination : chaque fichier reçoit la conversion qui lui convient pour cette app
 * (ou reste tel quel s'il y est déjà lisible). « Autre format » laisse choisir le format d'arrivée soi-même.
 * Un fichier peut toujours recevoir une autre conversion, ou aucune.
 */

const AUTRE = "autre";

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
}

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

const signatureDe = (cible: Cible, options: Record<string, Valeurs>, modeles: Record<string, File | null>) => {
  const m = modeles[cible.id];
  return `${cible.id}|${JSON.stringify(options[cible.id])}|${m ? `${m.name}:${m.size}:${m.lastModified}` : ""}`;
};
const pluriel = (n: number, un: string, plusieurs: string) => `${n} ${n > 1 ? plusieurs : un}`;

export const Convertir: React.FC<{ catalogue: Catalogue }> = ({ catalogue }) => {
  const retenus = React.useMemo(lireReglages, []);
  const [entrees, setEntrees] = React.useState<Entree[]>([]);
  const [destinationId, setDestinationId] = React.useState<string>(() =>
    retenus.destination === AUTRE || catalogue.destinations.some((d) => d.id === retenus.destination)
      ? retenus.destination! : catalogue.destinations[0]?.id ?? AUTRE);
  const [cibleManuelle, setCibleManuelle] = React.useState<string | null>(() =>
    catalogue.cibles.some((c) => c.id === retenus.cibleManuelle) ? retenus.cibleManuelle! : null);
  const [options, setOptions] = React.useState(() => optionsDepart(catalogue, retenus.options));
  // Modèles choisis pour cette session (un fichier ne se retient pas d'une visite à l'autre)
  const [modeles, setModeles] = React.useState<Record<string, File | null>>({});
  const manqueModele = (c: Cible) => optionFichier(c) !== null && !modeles[c.id];
  const [progression, setProgression] = React.useState<{ fait: number; total: number } | null>(null);
  const [erreurArchive, setErreurArchive] = React.useState<string | null>(null);
  const enCours = progression !== null;

  React.useEffect(() => {
    enregistrerReglages({ destination: destinationId, cibleManuelle, options });
  }, [destinationId, cibleManuelle, options]);

  const parId = React.useMemo(() => new Map(catalogue.cibles.map((c) => [c.id, c])), [catalogue]);
  const destination: Destination | null = catalogue.destinations.find((d) => d.id === destinationId) ?? null;

  const modifier = (cle: string, maj: Partial<Entree>) =>
    setEntrees((liste) => liste.map((e) => (e.cle === cle ? { ...e, ...maj } : e)));

  const ajouter = (fichiers: FileList | File[]) => {
    const nouvelles: Entree[] = Array.from(fichiers).map((fichier) => ({
      cle: `f${++compteur}`, fichier, cibles: null, choix: "auto", etat: { etape: "attente" },
    }));
    if (!nouvelles.length) return;
    setEntrees((liste) => [...liste, ...nouvelles]);
    for (const e of nouvelles) {
      if (!catalogue.sources.includes(extensionDe(e.fichier.name))) {
        modifier(e.cle, { cibles: [] });
        continue;
      }
      analyser(e.fichier)
        .then((cibles) => modifier(e.cle, { cibles }))
        .catch((err) => modifier(e.cle, { cibles: [], erreurAnalyse: err instanceof Error ? err.message : String(err) }));
    }
  };

  // « Autre format » : le format choisi, ou à défaut celui qui convient au plus de fichiers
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

  const lignes = entrees.map((e) => {
    const plan = planDe(e);
    const signature = plan.type === "convertir" ? signatureDe(plan.cible, options, modeles) : null;
    const fait = e.etat.etape === "ok" || e.etat.etape === "erreur";
    const perime = fait && (e.etat as { signature: string }).signature !== signature;
    return { entree: e, plan, signature, perime };
  });

  // Les conversions sont déterministes : un échec avec les mêmes réglages échouerait de nouveau, on ne le relance pas
  const aConvertir = lignes.filter((l) => l.plan.type === "convertir" && !manqueModele(l.plan.cible)
    && (l.entree.etat.etape === "attente" || l.perime));
  const ciblesUtilisees = [...new Map(lignes.flatMap((l) => (l.plan.type === "convertir" ? [[l.plan.cible.id, l.plan.cible]] as const : []))).values()];
  const ciblesAvecOptions = (ciblesUtilisees.length ? ciblesUtilisees : destination ? [] : cibleAutre ? [cibleAutre] : [])
    .filter((c) => c.options.length);
  const analyseEnCours = entrees.some((e) => e.cibles === null);

  const convertis = lignes.filter((l) => l.entree.etat.etape === "ok" && !l.perime);
  const fichiersConvertis = convertis.flatMap((l) => (l.entree.etat as { resultat: Resultat }).resultat.fichiers);
  const prets = destination ? lignes.filter((l) => l.plan.type === "pret") : [];
  const bilan = {
    convertis: convertis.length,
    echecs: lignes.filter((l) => l.entree.etat.etape === "erreur" && !l.perime).length,
    prets: prets.length,
    laisses: lignes.filter((l) => ["non-pris", "inutilisable"].includes(l.plan.type)).length,
    aRefaire: lignes.filter((l) => l.perime && l.plan.type === "convertir").length,
  };

  const lancer = async () => {
    const travail = aConvertir.map((l) => ({ cle: l.entree.cle, fichier: l.entree.fichier, cible: (l.plan as { cible: Cible }).cible, signature: l.signature! }));
    if (!travail.length) return;
    setErreurArchive(null);
    setProgression({ fait: 0, total: travail.length });
    for (const [i, t] of travail.entries()) {
      modifier(t.cle, { etat: { etape: "en-cours" } });
      try {
        const resultat = await convertir(t.fichier, t.cible.id, options[t.cible.id], modeles[t.cible.id] ?? null);
        modifier(t.cle, { etat: { etape: "ok", resultat, signature: t.signature } });
      } catch (err) {
        modifier(t.cle, { etat: { etape: "erreur", signature: t.signature,
          message: err instanceof Error ? err.message : String(err), technique: err instanceof ErreurApi ? err.technique : null } });
      }
      setProgression({ fait: i + 1, total: travail.length });
    }
    setProgression(null);
  };

  const archiver = async () => {
    setErreurArchive(null);
    try {
      const originaux = await Promise.all(prets.map((l) => fichierTelQuel(l.entree.fichier)));
      await telechargerTout([...fichiersConvertis, ...originaux], destination ? `pour-${destination.id}.zip` : "conversions.zip");
    } catch (err) {
      setErreurArchive(err instanceof Error ? err.message : "Archive impossible.");
    }
  };
  const archivable = fichiersConvertis.length > 0 && fichiersConvertis.length + prets.length > 1;

  const changerOption = (cible: Cible, id: string, valeur: Valeur) =>
    setOptions((o) => ({ ...o, [cible.id]: { ...o[cible.id], [id]: valeur } }));

  const libelleBouton = enCours ? `Conversion… ${progression!.fait}/${progression!.total}`
    : aConvertir.length ? `Convertir ${aConvertir.length > 1 ? `${aConvertir.length} fichiers` : "le fichier"}`
    : bilan.convertis ? "Tout est converti" : "Convertir";
  const actions = (
    <Actions libelle={libelleBouton} desactive={!aConvertir.length || enCours || analyseEnCours} onConvertir={lancer}
      progression={progression} archivable={archivable && !enCours} onArchiver={archiver}
      nomArchive={destination ? `Tout télécharger pour ${destination.nom} (.zip)` : "Tout télécharger (.zip)"} />
  );

  return (
    <>
      <div className="nn-page-head">
        <div>
          <h1 className="nn-page-title">Convertir des fichiers</h1>
          <p className="nn-page-subtitle">
            Pour utiliser n'importe quel document dans les apps de la suite. Tout se fait sur ce poste, sans IA ni connexion.
          </p>
        </div>
      </div>

      <div className={`grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_340px] ${entrees.length ? "pb-28 lg:pb-0" : ""}`}>
        <aside aria-label="Réglages de la conversion" className="flex flex-col gap-4 lg:sticky lg:top-20 lg:col-start-2 lg:row-start-1">
          <section aria-labelledby="titre-destination" className="nn-card flex flex-col gap-3 p-5">
            <h2 id="titre-destination" className="m-0 text-[17px] font-bold text-ink">Pour quelle app ?</h2>
            <ChoixDestination destinations={catalogue.destinations} choisie={destinationId} onChoisir={setDestinationId} desactive={enCours} />
            <p className="m-0 text-[13px] leading-snug text-ink-muted">
              {destination ? destination.description : "Choisissez vous-même le format d'arrivée."}
            </p>
            {!destination && (
              <ChoixFormat cibles={analysees.length ? disponibles : catalogue.cibles} choisie={cibleAutre?.id ?? null}
                compte={analysees.length > 1 ? compte : null} total={analysees.length}
                onChoisir={setCibleManuelle} desactive={enCours} />
            )}
          </section>

          {ciblesAvecOptions.map((c) => (
            <fieldset key={c.id} className="nn-card m-0 flex flex-col gap-4 p-5" disabled={enCours}>
              <legend className="float-left mb-1 w-full p-0 text-sm font-bold text-ink">Options · {c.libelle}</legend>
              {c.options.map((o) => (
                o.type === "fichier"
                  ? <ChampModele key={o.id} cible={c} option={o} fichier={modeles[c.id] ?? null}
                      onChange={(f) => setModeles((m) => ({ ...m, [c.id]: f }))} />
                  : <ChampOption key={o.id} cible={c} option={o} valeur={options[c.id][o.id]} onChange={(v) => changerOption(c, o.id, v)} />
              ))}
            </fieldset>
          ))}

          {entrees.length > 0 && (
            <section aria-label="Lancer la conversion" className="nn-card hidden flex-col gap-3 p-5 lg:flex">
              <Bilan {...bilan} destination={destination} />
              {actions}
            </section>
          )}
          {erreurArchive && <Alerte>{erreurArchive}</Alerte>}
        </aside>

        <section aria-labelledby="titre-fichiers" className="nn-card flex flex-col gap-4 p-5 sm:p-6 lg:col-start-1 lg:row-start-1">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 id="titre-fichiers" className="m-0 text-[17px] font-bold text-ink">Vos fichiers</h2>
            {entrees.length > 0 && (
              <button type="button" className="text-sm text-accent underline-offset-2 hover:underline disabled:opacity-50"
                onClick={() => setEntrees([])} disabled={enCours}>
                Tout retirer
              </button>
            )}
          </div>
          <Depot accept={catalogue.sources.join(",")} compact={entrees.length > 0} onFichiers={ajouter} tailleMax={catalogue.taille_max} />
          {entrees.length > 0 && (
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {lignes.map(({ entree, plan, perime }) => (
                <LigneFichier key={entree.cle} entree={entree} plan={plan} perime={perime} destination={destination} parId={parId}
                  manqueModele={plan.type === "convertir" && manqueModele(plan.cible)}
                  desactive={enCours} onChoix={(choix) => modifier(entree.cle, { choix })}
                  onRetirer={() => setEntrees((liste) => liste.filter((e) => e.cle !== entree.cle))} />
              ))}
            </ul>
          )}
        </section>
      </div>

      {entrees.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-10 flex flex-col gap-2 border-t border-line bg-surface px-4 py-3 shadow-lg lg:hidden">
          <Bilan {...bilan} destination={destination} />
          {actions}
        </div>
      )}
    </>
  );
};

/* ---------- Choix de l'app et du format ---------- */

const ChoixDestination: React.FC<{ destinations: Destination[]; choisie: string; desactive: boolean; onChoisir: (id: string) => void }> = ({ destinations, choisie, desactive, onChoisir }) => (
  <div role="radiogroup" aria-labelledby="titre-destination" className="grid grid-cols-2 gap-2">
    {[...destinations.map((d) => ({ id: d.id, nom: d.nom })), { id: AUTRE, nom: "Autre format" }].map((d) => (
      <button key={d.id} type="button" role="radio" aria-checked={d.id === choisie} disabled={desactive} onClick={() => onChoisir(d.id)}
        className={`rounded-lg border px-3 py-2 text-left text-sm font-medium transition-colors disabled:cursor-not-allowed ${
          d.id === choisie ? "border-accent bg-accent-softer text-ink ring-1 ring-accent" : "border-line bg-surface text-ink-body hover:border-line-strong hover:bg-surface-2"
        } ${d.id === AUTRE ? "col-span-2" : ""}`}>
        {d.nom}
      </button>
    ))}
  </div>
);

const ChoixFormat: React.FC<{ cibles: Cible[]; choisie: string | null; compte: ((id: string) => number) | null; total: number; desactive: boolean; onChoisir: (id: string) => void }> = ({ cibles, choisie, compte, total, desactive, onChoisir }) => (
  <div className="flex flex-col gap-1.5">
    <label htmlFor="format-arrivee" className="text-sm font-medium text-ink">Format d'arrivée</label>
    <select id="format-arrivee" className="nn-input" value={choisie ?? ""} disabled={desactive || !cibles.length}
      onChange={(e) => onChoisir(e.target.value)}>
      {!cibles.length && <option value="">Aucun format possible</option>}
      {cibles.map((c) => (
        <option key={c.id} value={c.id}>
          {c.libelle} ({c.extension}){compte ? ` · ${compte(c.id)}/${total} fichiers` : ""}
        </option>
      ))}
    </select>
    {choisie && (() => {
      const c = cibles.find((x) => x.id === choisie);
      return c ? <span className="text-[13px] text-ink-muted">{c.description}{c.pour.length ? ` Utilisé par ${c.pour.join(", ")}.` : ""}</span> : null;
    })()}
  </div>
);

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
const ChampModele: React.FC<{ cible: Cible; option: Option; fichier: File | null; onChange: (f: File | null) => void }> = ({ cible, option, fichier, onChange }) => {
  const id = `option-${cible.id}-${option.id}`;
  const champ = React.useRef<HTMLInputElement>(null);
  return (
    <div className="flex flex-col gap-1.5">
      <span id={`${id}-titre`} className="text-sm font-medium text-ink">{option.libelle}</span>
      {fichier ? (
        <div className="flex items-center gap-2 rounded border border-line bg-surface px-3 py-2">
          <IconeFichier extension={extensionDe(fichier.name)} />
          <span className="min-w-0 flex-1 truncate text-sm text-ink" title={fichier.name}>{fichier.name}</span>
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" onClick={() => champ.current?.click()}>
            Changer
          </button>
        </div>
      ) : (
        <button type="button" className="nn-btn nn-btn-secondary" aria-describedby={`${id}-titre ${id}-aide`} onClick={() => champ.current?.click()}>
          Choisir le modèle ({option.accepte.join(", ")})
        </button>
      )}
      <input ref={champ} id={id} type="file" accept={option.accepte.join(",")} className="hidden" aria-labelledby={`${id}-titre`}
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onChange(f); e.target.value = ""; }} />
      {option.aide && <span id={`${id}-aide`} className="text-[13px] text-ink-muted">{option.aide}</span>}
    </div>
  );
};

/* ---------- Action, progression et bilan ---------- */

const Actions: React.FC<{
  libelle: string; desactive: boolean; onConvertir: () => void; progression: { fait: number; total: number } | null;
  archivable: boolean; nomArchive: string; onArchiver: () => void;
}> = ({ libelle, desactive, onConvertir, progression, archivable, nomArchive, onArchiver }) => (
  <div className="flex flex-col gap-2">
    {progression && (
      <div role="progressbar" aria-label="Progression" aria-valuemin={0} aria-valuemax={progression.total} aria-valuenow={progression.fait}
        className="h-1.5 overflow-hidden rounded-full bg-surface-3">
        <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${(progression.fait / progression.total) * 100}%` }} />
      </div>
    )}
    <div className="flex flex-col gap-2">
      {/* Tout est converti : le téléchargement devient l'action principale */}
      {!(desactive && archivable && !progression) && (
        <button type="button" className="nn-btn nn-btn-primary w-full justify-center" onClick={onConvertir} disabled={desactive}>{libelle}</button>
      )}
      {archivable && (
        <button type="button" className={`nn-btn w-full justify-center ${desactive && !progression ? "nn-btn-primary" : "nn-btn-secondary"}`} onClick={onArchiver}>
          <IconeTelecharger /> {nomArchive}
        </button>
      )}
    </div>
  </div>
);

const Bilan: React.FC<{ convertis: number; echecs: number; prets: number; laisses: number; aRefaire: number; destination: Destination | null }> = ({ convertis, echecs, prets, laisses, aRefaire, destination }) => {
  const morceaux: React.ReactNode[] = [];
  if (convertis) morceaux.push(<span key="c" className="nn-chip nn-chip-success">{pluriel(convertis, "converti", "convertis")}</span>);
  if (echecs) morceaux.push(<span key="e" className="nn-chip nn-chip-danger">{pluriel(echecs, "échec", "échecs")}</span>);
  if (aRefaire) morceaux.push(<span key="r" className="nn-chip nn-chip-warning">{pluriel(aRefaire, "à refaire", "à refaire")}</span>);
  if (prets) morceaux.push(<span key="p" className="nn-chip">{pluriel(prets, "déjà prêt", "déjà prêts")}{destination ? ` pour ${destination.nom}` : ""}</span>);
  if (laisses) morceaux.push(<span key="l" className="nn-chip">{pluriel(laisses, "laissé de côté", "laissés de côté")}</span>);
  return morceaux.length ? <p aria-live="polite" className="m-0 flex flex-wrap gap-1.5">{morceaux}</p> : null;
};

/* ---------- Dépôt de fichiers ---------- */

const Depot: React.FC<{ accept: string; compact: boolean; tailleMax: number; onFichiers: (f: FileList) => void }> = ({ accept, compact, tailleMax, onFichiers }) => {
  const champ = React.useRef<HTMLInputElement>(null);
  const [survol, setSurvol] = React.useState(false);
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
          {compact ? "Déposez d'autres fichiers ici" : "Glissez vos fichiers ici"}
        </span>
        {!compact && (
          <span className="text-[13px] text-ink-muted">
            Word, PDF, PowerPoint, Excel, CSV, JSON, HTML, texte, schémas draw.io, projets Mapline, images ·
            {" "}{Math.round(tailleMax / 1024 / 1024)} Mo max par fichier
          </span>
        )}
      </div>
      <button type="button" className="nn-btn nn-btn-secondary" onClick={() => champ.current?.click()}>
        Choisir des fichiers
      </button>
      <input ref={champ} type="file" multiple accept={accept} className="hidden"
        onChange={(e) => { if (e.target.files) onFichiers(e.target.files); e.target.value = ""; }} />
    </div>
  );
};

/* ---------- Un fichier déposé, ce qui lui arrivera, et son résultat ---------- */

const LigneFichier: React.FC<{
  entree: Entree; plan: Plan; perime: boolean; destination: Destination | null; parId: Map<string, Cible>;
  manqueModele: boolean; desactive: boolean; onChoix: (choix: string) => void; onRetirer: () => void;
}> = ({ entree, plan, perime, destination, parId, manqueModele, desactive, onChoix, onRetirer }) => {
  const { fichier, cibles, etat } = entree;
  const ext = extensionDe(fichier.name);
  const pourQui = destination ? destination.nom : null;

  let statut: React.ReactNode;
  if (plan.type === "analyse") statut = <span className="text-ink-muted">Analyse…</span>;
  else if (entree.erreurAnalyse) statut = <span className="text-danger-text">{entree.erreurAnalyse}</span>;
  else if (plan.type === "non-pris") statut = <span className="text-warning-text">Format non pris en charge</span>;
  else if (plan.type === "pret") statut = <span className="nn-chip">Déjà prêt pour {pourQui} : gardé tel quel</span>;
  else if (plan.type === "ignore") statut = <span className="text-ink-subtle">Ne sera pas converti</span>;
  else if (plan.type === "inutilisable") statut = <span className="text-ink-subtle">{pourQui ? `Pas utile pour ${pourQui} : choisissez une conversion` : "Ne se convertit pas dans ce format"}</span>;
  else if (etat.etape === "en-cours") statut = <span className="text-accent">Conversion en {plan.cible.libelle}…</span>;
  else if (manqueModele && (etat.etape === "attente" || perime)) statut = <span className="text-warning-text">→ {plan.cible.libelle} : choisissez le modèle à droite</span>;
  else if (perime) statut = <span className="nn-chip nn-chip-warning">Réglages modifiés : à refaire</span>;
  else if (etat.etape === "ok") statut = <span className="nn-chip nn-chip-success">Converti en {plan.cible.libelle}</span>;
  else if (etat.etape === "erreur") statut = <span className="nn-chip nn-chip-danger">Échec</span>;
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
        {cibles && cibles.length > 0 && (
          <select className="nn-input w-auto max-w-[220px] py-1 text-[13px]" value={automatique ? "auto" : entree.choix} disabled={desactive}
            aria-label={`Conversion de ${fichier.name}`} onChange={(e) => onChoix(e.target.value)}>
            <option value="auto">{pourQui ? `Automatique pour ${pourQui}` : "Format choisi à droite"}</option>
            {cibles.map((id) => parId.get(id)).filter(Boolean).map((c) => (
              <option key={c!.id} value={c!.id}>{c!.libelle} ({c!.extension})</option>
            ))}
            <option value="ignorer">Ne pas convertir</option>
          </select>
        )}
        <button type="button" className="nn-icon-btn" onClick={onRetirer} disabled={desactive}
          aria-label={`Retirer ${fichier.name}`} title="Retirer">
          <IconeCroix />
        </button>
      </div>
      {etat.etape === "erreur" && !perime && <ErreurFichier message={etat.message} technique={etat.technique} />}
      {etat.etape === "ok" && <Sortie resultat={etat.resultat} perime={perime} aRefaire={plan.type === "convertir"} />}
    </li>
  );
};

const ErreurFichier: React.FC<{ message: string; technique: string | null }> = ({ message, technique }) => (
  <div role="alert" className="flex gap-2 rounded border border-danger bg-danger-soft px-3 py-2.5 text-sm text-danger-text">
    <span className="mt-0.5 shrink-0"><IconeErreur /></span>
    <div className="flex min-w-0 flex-col gap-1">
      <span>{message}</span>
      {technique && (
        <details className="text-[13px]">
          <summary className="cursor-pointer select-none">Détails techniques</summary>
          <code className="mt-1 block whitespace-pre-wrap break-words font-mono text-[12px]">{technique}</code>
        </details>
      )}
    </div>
  </div>
);

const Sortie: React.FC<{ resultat: Resultat; perime: boolean; aRefaire: boolean }> = ({ resultat, perime, aRefaire }) => {
  const [ouvert, setOuvert] = React.useState(false);
  return (
    <div className="flex flex-col gap-2 border-t border-line pt-3">
      {perime && (
        <p className="m-0 text-[13px] text-ink-muted">
          {aRefaire
            ? "Résultat obtenu avec les réglages précédents : toujours téléchargeable, ou à refaire avec le bouton Convertir."
            : "Résultat d'une conversion précédente : toujours téléchargeable, mais pas compris dans le .zip."}
        </p>
      )}
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {resultat.fichiers.map((f: FichierConverti) => (
          <li key={f.nom} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-ink-body" title={f.nom}>{f.nom}</span>
            <span className="text-[13px] text-ink-subtle">{taille(f.taille)}</span>
            <button type="button" className="nn-btn nn-btn-soft" onClick={() => telecharger(f)}>
              <IconeTelecharger /> Télécharger
            </button>
          </li>
        ))}
      </ul>
      {resultat.rapport.length > 0 && (
        <ul className="m-0 flex list-none flex-col gap-1 p-0 text-[13px] text-ink-muted">
          {resultat.rapport.map((ligne, i) => (
            <li key={i} className="flex gap-2"><span className="mt-px shrink-0 text-success"><IconeOk /></span>{ligne}</li>
          ))}
        </ul>
      )}
      {resultat.avertissements.length > 0 && (
        <div className="flex gap-2 rounded border border-warning-line bg-warning-soft px-3 py-2.5 text-[13px] text-warning-text">
          <span className="mt-px shrink-0"><IconeAttention /></span>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {resultat.avertissements.map((ligne, i) => <li key={i}>{ligne}</li>)}
          </ul>
        </div>
      )}
      {aUnApercu(resultat) && (
        <div>
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}>
            {ouvert ? "Masquer l'aperçu" : "Voir l'aperçu"}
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
