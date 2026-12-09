import React from "react";
import { Catalogue, Cible } from "./api";

/** Types de fichiers sous leur nom courant (une extension n'est pas parlante pour tout le monde). */
const TYPES: { nom: string; extensions: string[] }[] = [
  { nom: "Word", extensions: [".docx"] },
  { nom: "PDF", extensions: [".pdf"] },
  { nom: "PowerPoint", extensions: [".pptx"] },
  { nom: "Excel", extensions: [".xlsx"] },
  { nom: "CSV", extensions: [".csv"] },
  { nom: "JSON", extensions: [".json"] },
  { nom: "Page HTML", extensions: [".html", ".htm"] },
  { nom: "Markdown", extensions: [".md"] },
  { nom: "Texte", extensions: [".txt"] },
  { nom: "Schéma draw.io", extensions: [".drawio", ".dio", ".xml"] },
  { nom: "Projet Mapline", extensions: [".mapline", ".missionmap"] },
  { nom: "Image PNG", extensions: [".png"] },
  { nom: "Image SVG", extensions: [".svg"] },
  { nom: "Image JPEG", extensions: [".jpg", ".jpeg"] },
  { nom: "Image WebP", extensions: [".webp"] },
  { nom: "Image GIF", extensions: [".gif"] },
  { nom: "Image BMP", extensions: [".bmp"] },
  { nom: "Image TIFF", extensions: [".tif", ".tiff"] },
];

const typesDe = (extensions: string[]) => TYPES.filter((t) => t.extensions.some((e) => extensions.includes(e)));
const sansPoint = (extensions: string[]) => extensions.map((e) => e.replace(".", "")).join(", ");

/** « Word, PDF, PowerPoint… », les extensions exactes en info-bulle. */
const Depuis: React.FC<{ extensions: string[] }> = ({ extensions }) => (
  <span title={`Extensions : ${sansPoint(extensions)}`}>{typesDe(extensions).map((t) => t.nom).join(", ")}</span>
);

const DRAWIO_SEULEMENT = (ext: string, c: Cible) => [".png", ".svg"].includes(ext) && !["png", "jpeg", "webp"].includes(c.id);

/** Toutes les conversions : par type de fichier de départ, par destination, et par famille. */
export const Formats: React.FC<{ catalogue: Catalogue }> = ({ catalogue }) => {
  const familles = [...new Set(catalogue.cibles.map((c) => c.famille))];
  const parId = new Map(catalogue.cibles.map((c) => [c.id, c]));
  const types = typesDe(catalogue.sources);
  const [type, setType] = React.useState("");
  const choisi = types.find((t) => t.nom === type) ?? null;

  return (
    <>
      <div className="nn-page-head">
        <div>
          <h1 className="nn-page-title">Formats</h1>
          <p className="nn-page-subtitle">Ce que ConvertHub sait faire, et pour quelle app de la suite.</p>
        </div>
      </div>

      <section aria-labelledby="titre-chercher" className="nn-card flex flex-col gap-4 p-5 sm:p-6">
        <h2 id="titre-chercher" className="m-0 text-[17px] font-bold text-ink">Que faire de mon fichier ?</h2>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="type-depart" className="text-sm font-medium text-ink">J'ai un fichier…</label>
          <select id="type-depart" className="nn-input max-w-sm" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">Choisir le type de fichier</option>
            {types.map((t) => <option key={t.nom} value={t.nom}>{t.nom} ({sansPoint(t.extensions)})</option>)}
          </select>
        </div>
        {choisi && <Possibilites type={choisi} catalogue={catalogue} />}
      </section>

      <section aria-labelledby="titre-apps" className="flex flex-col gap-3">
        <h2 id="titre-apps" className="m-0 text-[19px] font-bold text-ink">Par destination</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {catalogue.destinations.map((d) => (
            <div key={d.id} className="nn-card flex flex-col gap-3 p-5">
              <h3 className="m-0 text-[16px] font-bold text-ink">{d.bouton || d.nom}</h3>
              <ul className="m-0 flex flex-col gap-2 pl-5 text-sm text-ink-body">
                {d.preferences.map((id) => parId.get(id)).filter(Boolean).map((c) => (
                  <li key={c!.id}>
                    <span className="font-medium text-ink">{c!.libelle}</span>
                    <span className="text-ink-muted"> depuis <Depuis extensions={c!.sources} /></span>
                  </li>
                ))}
                {d.tel_quel.length > 0 && (
                  <li><span className="font-medium text-ink">Lus tels quels</span>
                    <span className="text-ink-muted"> : <Depuis extensions={d.tel_quel} /></span></li>
                )}
              </ul>
            </div>
          ))}
        </div>
      </section>

      {familles.map((famille) => (
        <section key={famille} aria-labelledby={`famille-${famille}`} className="flex flex-col gap-3">
          <h2 id={`famille-${famille}`} className="m-0 text-[19px] font-bold text-ink">{famille}</h2>
          <div className="nn-card overflow-x-auto">
            <table className="w-full min-w-[640px] table-fixed border-collapse text-left text-sm">
              <colgroup><col className="w-[24%]" /><col className="w-[32%]" /><col /></colgroup>
              <thead>
                <tr className="border-b border-line text-[13px] text-ink-muted">
                  <th scope="col" className="px-5 py-3 font-medium">Vers</th>
                  <th scope="col" className="px-5 py-3 font-medium">Depuis</th>
                  <th scope="col" className="px-5 py-3 font-medium">Résultat</th>
                </tr>
              </thead>
              <tbody>
                {catalogue.cibles.filter((c) => c.famille === famille).map((c) => (
                  <tr key={c.id} className="border-b border-line align-top last:border-b-0">
                    <th scope="row" className="px-5 py-3 font-medium text-ink">
                      {c.libelle} <span className="font-mono text-[12px] font-normal text-ink-subtle">{c.extension}</span>
                    </th>
                    <td className="px-5 py-3 text-ink-body"><Depuis extensions={c.sources} /></td>
                    <td className="px-5 py-3 text-ink-muted">{c.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <p className="m-0 text-[13px] text-ink-muted">
        Les images PNG et SVG ne vont vers Markdown, Mapline, draw.io, Word ou HTML que si elles ont été exportées de draw.io
        avec « Inclure une copie du schéma ». Survolez une liste de types pour voir les extensions exactes.
      </p>
    </>
  );
};

/** Ce qu'on peut obtenir d'un type de fichier, et les apps qui le lisent déjà tel quel. */
const Possibilites: React.FC<{ type: { nom: string; extensions: string[] }; catalogue: Catalogue }> = ({ type, catalogue }) => {
  const cibles = catalogue.cibles.filter((c) => type.extensions.some((e) => c.sources.includes(e)));
  const lisent = catalogue.destinations.filter((d) => type.extensions.some((e) => d.tel_quel.includes(e)));
  return (
    <div aria-live="polite" className="flex flex-col gap-3">
      {lisent.length > 0 && (
        <p className="m-0 text-sm text-ink-body">
          Déjà lisible tel quel par <span className="font-medium text-ink">{lisent.map((d) => d.bouton || d.nom).join(", ")}</span> : rien à convertir.
        </p>
      )}
      {cibles.length ? (
        <>
          <p className="m-0 text-sm text-ink-body">Avec un fichier {type.nom}, vous pouvez obtenir :</p>
          <ul className="m-0 grid list-none gap-2 p-0 sm:grid-cols-2">
            {cibles.map((c) => (
              <li key={c.id} className="flex flex-col gap-1 rounded-lg border border-line bg-surface px-4 py-3">
                <span className="text-sm font-medium text-ink">
                  {c.libelle} <span className="font-mono text-[12px] font-normal text-ink-subtle">{c.extension}</span>
                </span>
                <span className="text-[13px] text-ink-muted">
                  {c.description}{c.pour.length ? ` Pour ${c.pour.join(", ")}.` : ""}
                  {type.extensions.some((e) => DRAWIO_SEULEMENT(e, c)) ? " Seulement si l'image contient un schéma draw.io." : ""}
                </span>
              </li>
            ))}
          </ul>
        </>
      ) : (
        <p className="m-0 text-sm text-ink-muted">Aucune conversion pour ce type de fichier.</p>
      )}
    </div>
  );
};
