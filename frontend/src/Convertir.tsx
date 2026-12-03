import React from "react";
import {
  Catalogue, Cible, FichierConverti, Resultat, Valeurs,
  analyser, blobDe, convertir, extensionDe, taille, telecharger, telechargerTout,
} from "./api";
import { IconeFichier, IconeTelecharger, IconeCroix, IconeDepot } from "./icones";

type Etat =
  | { etape: "attente" }
  | { etape: "en-cours" }
  | { etape: "ok"; resultat: Resultat }
  | { etape: "erreur"; message: string };

interface Entree {
  cle: string;
  fichier: File;
  cibles: string[] | null; // null : analyse en cours
  erreurAnalyse?: string;
  etat: Etat;
}

let compteur = 0;

const valeursParDefaut = (cible: Cible): Valeurs =>
  Object.fromEntries(cible.options.map((o) => [o.id, o.defaut]));

export const Convertir: React.FC<{ catalogue: Catalogue }> = ({ catalogue }) => {
  const [entrees, setEntrees] = React.useState<Entree[]>([]);
  const [cibleId, setCibleId] = React.useState<string | null>(null);
  const [options, setOptions] = React.useState<Record<string, Valeurs>>(() =>
    Object.fromEntries(catalogue.cibles.map((c) => [c.id, valeursParDefaut(c)])));
  const [enCours, setEnCours] = React.useState(false);
  const [erreurArchive, setErreurArchive] = React.useState<string | null>(null);

  const modifier = (cle: string, maj: Partial<Entree>) =>
    setEntrees((liste) => liste.map((e) => (e.cle === cle ? { ...e, ...maj } : e)));

  const ajouter = (fichiers: FileList | File[]) => {
    const nouvelles: Entree[] = Array.from(fichiers).map((fichier) => ({
      cle: `f${++compteur}`, fichier, cibles: null, etat: { etape: "attente" },
    }));
    if (!nouvelles.length) return;
    setEntrees((liste) => [...liste.map((e) => ({ ...e, etat: { etape: "attente" } as Etat })), ...nouvelles]);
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

  const retirer = (cle: string) => setEntrees((liste) => liste.filter((e) => e.cle !== cle));
  const toutRetirer = () => { setEntrees([]); setCibleId(null); };
  const remettreAZero = () => setEntrees((liste) => liste.map((e) => ({ ...e, etat: { etape: "attente" } })));

  // Pour chaque format d'arrivée : combien de fichiers déposés peuvent y aller
  const analysees = entrees.filter((e) => e.cibles !== null);
  const compte = (id: string) => analysees.filter((e) => e.cibles!.includes(id)).length;
  const disponibles = catalogue.cibles.filter((c) => compte(c.id) > 0);

  // Choix automatique : le format qui convient au plus de fichiers, tant que rien n'est choisi
  React.useEffect(() => {
    if (cibleId && compte(cibleId) > 0) return;
    const meilleure = [...disponibles].sort((a, b) => compte(b.id) - compte(a.id))[0];
    setCibleId(meilleure ? meilleure.id : null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [entrees]);

  const cible = catalogue.cibles.find((c) => c.id === cibleId) ?? null;
  const aConvertir = cible ? analysees.filter((e) => e.cibles!.includes(cible.id)) : [];
  const resultats = entrees.flatMap((e) => (e.etat.etape === "ok" ? e.etat.resultat.fichiers : []));
  const analyseEnCours = entrees.some((e) => e.cibles === null);

  const choisir = (id: string) => { setCibleId(id); remettreAZero(); };
  const changerOption = (id: string, valeur: string | boolean) => {
    if (!cible) return;
    setOptions((o) => ({ ...o, [cible.id]: { ...o[cible.id], [id]: valeur } }));
    remettreAZero();
  };

  const lancer = async () => {
    if (!cible) return;
    setEnCours(true);
    setErreurArchive(null);
    for (const e of aConvertir) {
      modifier(e.cle, { etat: { etape: "en-cours" } });
      try {
        const resultat = await convertir(e.fichier, cible.id, options[cible.id]);
        modifier(e.cle, { etat: { etape: "ok", resultat } });
      } catch (err) {
        modifier(e.cle, { etat: { etape: "erreur", message: err instanceof Error ? err.message : String(err) } });
      }
    }
    setEnCours(false);
  };

  const archiver = async () => {
    setErreurArchive(null);
    try {
      await telechargerTout(resultats);
    } catch (err) {
      setErreurArchive(err instanceof Error ? err.message : "Archive impossible.");
    }
  };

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

      <section aria-labelledby="titre-fichiers" className="nn-card flex flex-col gap-4 p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="titre-fichiers" className="m-0 text-[17px] font-bold text-ink">1. Vos fichiers</h2>
          {entrees.length > 0 && (
            <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" onClick={toutRetirer}>
              Tout retirer
            </button>
          )}
        </div>
        <Depot accept={catalogue.sources.join(",")} compact={entrees.length > 0} onFichiers={ajouter} tailleMax={catalogue.taille_max} />
        {entrees.length > 0 && (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {entrees.map((e) => (
              <LigneFichier key={e.cle} entree={e} catalogue={catalogue} cible={cible} onRetirer={() => retirer(e.cle)} desactive={enCours} />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="titre-cible" className="nn-card flex flex-col gap-4 p-6">
        <h2 id="titre-cible" className="m-0 text-[17px] font-bold text-ink">2. Convertir en</h2>
        {entrees.length === 0 ? (
          <p className="m-0 text-sm text-ink-muted">
            Déposez des fichiers : les formats possibles s'affichent ici, avec les apps qui les utilisent.
          </p>
        ) : disponibles.length === 0 ? (
          <p className="m-0 text-sm text-ink-muted">{analyseEnCours ? "Analyse des fichiers…" : "Aucune conversion possible pour ces fichiers."}</p>
        ) : (
          <div role="radiogroup" aria-label="Format d'arrivée" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {disponibles.map((c) => (
              <CarteCible key={c.id} cible={c} choisie={c.id === cibleId} nombre={compte(c.id)} total={analysees.length}
                onChoisir={() => choisir(c.id)} desactive={enCours} />
            ))}
          </div>
        )}

        {cible && cible.options.length > 0 && entrees.length > 0 && (
          <fieldset className="m-0 flex flex-col gap-4 rounded-lg border border-line bg-surface-2 p-4" disabled={enCours}>
            <legend className="px-1 text-sm font-medium text-ink">Options · {cible.libelle}</legend>
            {cible.options.map((o) => (
              <ChampOption key={o.id} option={o} valeur={options[cible.id][o.id]} onChange={(v) => changerOption(o.id, v)} />
            ))}
          </fieldset>
        )}

        {entrees.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="nn-btn nn-btn-primary" onClick={lancer} disabled={!cible || !aConvertir.length || enCours || analyseEnCours}>
              {enCours ? "Conversion…" : cible
                ? `Convertir ${aConvertir.length > 1 ? `${aConvertir.length} fichiers` : "le fichier"} en ${cible.libelle}`
                : "Convertir"}
            </button>
            {resultats.length > 1 && !enCours && (
              <button type="button" className="nn-btn nn-btn-secondary" onClick={archiver}>
                <IconeTelecharger /> Tout télécharger (.zip)
              </button>
            )}
          </div>
        )}
        {erreurArchive && <Alerte>{erreurArchive}</Alerte>}
      </section>
    </>
  );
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
      } ${compact ? "flex-row gap-3 px-4 py-3" : "flex-col gap-3 px-6 py-10 text-center"}`}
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

/* ---------- Un fichier déposé et son résultat ---------- */

const LigneFichier: React.FC<{ entree: Entree; catalogue: Catalogue; cible: Cible | null; desactive: boolean; onRetirer: () => void }> = ({ entree, cible, desactive, onRetirer }) => {
  const { fichier, cibles, etat } = entree;
  const ext = extensionDe(fichier.name);
  let statut: React.ReactNode;
  if (cibles === null) statut = <span className="text-ink-muted">Analyse…</span>;
  else if (entree.erreurAnalyse) statut = <span className="text-danger-text">{entree.erreurAnalyse}</span>;
  else if (!cibles.length) statut = <span className="text-warning-text">Format non pris en charge</span>;
  else if (cible && !cibles.includes(cible.id)) statut = <span className="text-ink-subtle">Ne se convertit pas en {cible.libelle}</span>;
  else if (etat.etape === "en-cours") statut = <span className="text-accent">Conversion…</span>;
  else if (etat.etape === "ok") statut = <span className="nn-chip nn-chip-success">Converti</span>;
  else if (etat.etape === "erreur") statut = <span className="nn-chip nn-chip-danger">Échec</span>;
  else statut = <span className="text-ink-muted">{cibles.length} conversion{cibles.length > 1 ? "s" : ""} possible{cibles.length > 1 ? "s" : ""}</span>;

  return (
    <li className="flex flex-col gap-3 rounded-lg border border-line bg-surface px-4 py-3">
      <div className="flex items-center gap-3">
        <IconeFichier extension={ext} />
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="truncate text-sm font-medium text-ink" title={fichier.name}>{fichier.name}</span>
          <span className="text-[13px]">
            <span className="text-ink-subtle">{taille(fichier.size)} · </span>{statut}
          </span>
        </div>
        <button type="button" className="nn-icon-btn" onClick={onRetirer} disabled={desactive}
          aria-label={`Retirer ${fichier.name}`} title="Retirer">
          <IconeCroix />
        </button>
      </div>
      {etat.etape === "erreur" && <Alerte>{etat.message}</Alerte>}
      {etat.etape === "ok" && <Sortie resultat={etat.resultat} />}
    </li>
  );
};

const Sortie: React.FC<{ resultat: Resultat }> = ({ resultat }) => {
  const [ouvert, setOuvert] = React.useState(false);
  const image = resultat.fichiers.find((f) => f.type.startsWith("image/"));
  const aApercu = Boolean(resultat.apercu || image);
  return (
    <div className="flex flex-col gap-2 border-t border-line pt-3">
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {resultat.fichiers.map((f) => (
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
        <ul className="m-0 flex list-disc flex-col gap-1 rounded bg-surface-2 py-2 pl-8 pr-3 text-[13px] text-ink-muted">
          {resultat.rapport.map((ligne, i) => <li key={i}>{ligne}</li>)}
        </ul>
      )}
      {aApercu && (
        <div>
          <button type="button" className="text-sm text-accent underline-offset-2 hover:underline" aria-expanded={ouvert} onClick={() => setOuvert(!ouvert)}>
            {ouvert ? "Masquer l'aperçu" : "Voir l'aperçu"}
          </button>
          {ouvert && (resultat.apercu ? (
            <pre className="mt-2 max-h-[420px] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-surface-2 p-4 font-mono text-[13px] text-ink-body">
              {resultat.apercu}{resultat.apercu_tronque ? "\n…" : ""}
            </pre>
          ) : image ? <ApercuImage fichier={image} /> : null)}
        </div>
      )}
    </div>
  );
};

const ApercuImage: React.FC<{ fichier: FichierConverti }> = ({ fichier }) => {
  const [url, setUrl] = React.useState<string | null>(null);
  React.useEffect(() => {
    const u = URL.createObjectURL(blobDe(fichier));
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [fichier]);
  return url ? <img src={url} alt={`Aperçu de ${fichier.nom}`} className="mt-2 max-h-[320px] max-w-full rounded-lg border border-line" /> : null;
};

/* ---------- Choix du format d'arrivée ---------- */

const CarteCible: React.FC<{ cible: Cible; choisie: boolean; nombre: number; total: number; desactive: boolean; onChoisir: () => void }> = ({ cible, choisie, nombre, total, desactive, onChoisir }) => (
  <button
    type="button" role="radio" aria-checked={choisie} onClick={onChoisir} disabled={desactive}
    className={`flex flex-col gap-2 rounded-lg border p-4 text-left transition-colors disabled:cursor-not-allowed ${
      choisie ? "border-accent bg-accent-softer ring-1 ring-accent" : "border-line bg-surface hover:border-line-strong hover:bg-surface-2"
    }`}
  >
    <span className="flex items-baseline justify-between gap-2">
      <span className="text-[15px] font-bold text-ink">{cible.libelle}</span>
      <span className="font-mono text-[12px] text-ink-subtle">{cible.extension}</span>
    </span>
    <span className="text-[13px] leading-snug text-ink-muted">{cible.description}</span>
    <span className="mt-auto flex flex-wrap items-center gap-1.5 pt-1">
      {cible.pour.map((app) => <span key={app} className="nn-chip">{app}</span>)}
      {total > 1 && <span className="ml-auto text-[12px] text-ink-subtle">{nombre}/{total} fichiers</span>}
    </span>
  </button>
);

const ChampOption: React.FC<{ option: Catalogue["cibles"][number]["options"][number]; valeur: string | boolean; onChange: (v: string | boolean) => void }> = ({ option, valeur, onChange }) => {
  const id = `option-${option.id}`;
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
      <select id={id} className="nn-input max-w-sm" value={String(valeur)} onChange={(e) => onChange(e.target.value)}
        aria-describedby={option.aide ? `${id}-aide` : undefined}>
        {option.choix.map((c) => <option key={c.valeur} value={c.valeur}>{c.libelle}</option>)}
      </select>
      {option.aide && <span id={`${id}-aide`} className="text-[13px] text-ink-muted">{option.aide}</span>}
    </div>
  );
};

export const Alerte: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <p role="alert" className="m-0 rounded border border-danger bg-danger-soft px-4 py-3 text-sm text-danger-text">{children}</p>
);
