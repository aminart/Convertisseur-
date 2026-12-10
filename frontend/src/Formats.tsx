import React from "react";
import { Catalogue, Cible } from "./api";
import { t } from "./i18n";

/** Types de fichiers sous leur nom courant (une extension n'est pas parlante pour tout le monde), traduits à l'affichage. */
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
  <span title={t("Extensions : {liste}", { liste: sansPoint(extensions) })}>{typesDe(extensions).map((x) => t(x.nom)).join(", ")}</span>
);

const DRAWIO_SEULEMENT = (ext: string, c: Cible) => [".png", ".svg"].includes(ext) && !["png", "jpeg", "webp"].includes(c.id);

/** Toutes les conversions : par type de fichier de départ, et par famille. */
export const Formats: React.FC<{ catalogue: Catalogue }> = ({ catalogue }) => {
  const familles = [...new Set(catalogue.cibles.map((c) => c.famille))];
  const types = typesDe(catalogue.sources);
  const [type, setType] = React.useState("");
  const choisi = types.find((x) => x.nom === type) ?? null;

  return (
    <>
      <div className="nn-page-head">
        <div>
          <h1 className="nn-page-title">{t("Formats")}</h1>
          <p className="nn-page-subtitle">{t("Ce que ConvertHub sait faire.")}</p>
        </div>
      </div>

      <section aria-labelledby="titre-chercher" className="nn-card flex flex-col gap-4 p-5 sm:p-6">
        <h2 id="titre-chercher" className="m-0 text-[17px] font-bold text-ink">{t("Que faire de mon fichier ?")}</h2>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="type-depart" className="text-sm font-medium text-ink">{t("J'ai un fichier…")}</label>
          <select id="type-depart" className="nn-input max-w-sm" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">{t("Choisir le type de fichier")}</option>
            {types.map((x) => <option key={x.nom} value={x.nom}>{t(x.nom)} ({sansPoint(x.extensions)})</option>)}
          </select>
        </div>
        {choisi && <Possibilites type={choisi} catalogue={catalogue} />}
      </section>

      {familles.map((famille) => (
        <section key={famille} aria-labelledby={`famille-${famille}`} className="flex flex-col gap-3">
          <h2 id={`famille-${famille}`} className="m-0 text-[19px] font-bold text-ink">{famille}</h2>
          <div className="nn-card overflow-x-auto">
            <table className="w-full min-w-[640px] table-fixed border-collapse text-left text-sm">
              <colgroup><col className="w-[28%]" /><col /><col className="w-[24%]" /></colgroup>
              <thead>
                <tr className="border-b border-line text-[13px] text-ink-muted">
                  <th scope="col" className="px-5 py-3 font-medium">{t("Vers")}</th>
                  <th scope="col" className="px-5 py-3 font-medium">{t("Depuis")}</th>
                  <th scope="col" className="px-5 py-3 font-medium">{t("Pour")}</th>
                </tr>
              </thead>
              <tbody>
                {catalogue.cibles.filter((c) => c.famille === famille).map((c) => (
                  <tr key={c.id} className="border-b border-line align-top last:border-b-0">
                    <th scope="row" className="px-5 py-3 font-medium text-ink" title={c.description}>
                      {c.libelle} <span className="font-mono text-[12px] font-normal text-ink-subtle">{c.extension}</span>
                    </th>
                    <td className="px-5 py-3 text-ink-body"><Depuis extensions={c.sources} /></td>
                    <td className="px-5 py-3 text-ink-muted">{c.pour.join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <p className="m-0 text-[13px] text-ink-muted">{t("PNG et SVG vers Markdown, Mapline, draw.io, Word ou HTML : seulement s'ils contiennent un schéma draw.io.")}</p>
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
          {t("Déjà lisible par")} <span className="font-medium text-ink">{lisent.map((d) => d.bouton || d.nom).join(", ")}</span>.
        </p>
      )}
      {cibles.length ? (
        <>
          <p className="m-0 text-sm text-ink-body">{t("Peut devenir :")}</p>
          <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
            {cibles.map((c) => (
              <li key={c.id} className="rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink" title={c.description}>
                {c.libelle} <span className="font-mono text-[12px] text-ink-subtle">{c.extension}</span>
                {type.extensions.some((e) => DRAWIO_SEULEMENT(e, c)) && <span className="text-ink-muted"> *</span>}
              </li>
            ))}
          </ul>
          {cibles.some((c) => type.extensions.some((e) => DRAWIO_SEULEMENT(e, c))) && (
            <p className="m-0 text-[13px] text-ink-muted">{t("* si l'image contient un schéma draw.io.")}</p>
          )}
        </>
      ) : (
        <p className="m-0 text-sm text-ink-muted">{t("Aucune conversion pour ce type de fichier.")}</p>
      )}
    </div>
  );
};
