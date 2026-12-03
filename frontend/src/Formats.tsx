import React from "react";
import { Catalogue } from "./api";

const liste = (extensions: string[]) => extensions.map((e) => e.replace(".", "")).join(", ");

/** Toutes les conversions, rangées par famille, et un guide par app de la suite. */
export const Formats: React.FC<{ catalogue: Catalogue }> = ({ catalogue }) => {
  const familles = [...new Set(catalogue.cibles.map((c) => c.famille))];
  const apps = ["SpecGen", "Mapline", "DocAnalyser", "AuditErgo"].filter((a) => catalogue.cibles.some((c) => c.pour.includes(a)));
  return (
    <>
      <div className="nn-page-head">
        <div>
          <h1 className="nn-page-title">Formats</h1>
          <p className="nn-page-subtitle">Ce que le Convertisseur sait faire, et pour quelle app de la suite.</p>
        </div>
      </div>

      <section aria-labelledby="titre-apps" className="flex flex-col gap-3">
        <h2 id="titre-apps" className="m-0 text-[19px] font-bold text-ink">Pour les apps de la suite</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {apps.map((app) => (
            <div key={app} className="nn-card flex flex-col gap-3 p-5">
              <h3 className="m-0 text-[16px] font-bold text-ink">{app}</h3>
              <ul className="m-0 flex flex-col gap-2 pl-5 text-sm text-ink-body">
                {catalogue.cibles.filter((c) => c.pour.includes(app)).map((c) => (
                  <li key={c.id}>
                    <span className="font-medium text-ink">{c.libelle}</span>
                    <span className="text-ink-muted"> depuis {liste(c.sources)}</span>
                  </li>
                ))}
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
                    <td className="px-5 py-3 font-mono text-[13px] text-ink-body">{liste(c.sources)}</td>
                    <td className="px-5 py-3 text-ink-muted">{c.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <p className="m-0 text-[13px] text-ink-muted">
        Les images .png et .svg ne vont vers Markdown, Mapline, draw.io, Word ou HTML que si elles ont été exportées de draw.io
        avec « Inclure une copie du schéma ».
      </p>
    </>
  );
};
