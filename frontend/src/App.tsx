import React from "react";
import { Catalogue, chargerCatalogue } from "./api";
import { Alerte, Convertir, GUIDE } from "./Convertir";
import { Formats } from "./Formats";

/*
 * En-tête commun de la suite (nn-appbar) et ses trois zones dans cet ordre ; titre de page (nn-page-head) ; jetons
 * Night Navy. Seule l'icône de l'app a sa couleur propre.
 */

type Page = "convertir" | "formats" | "a-propos";

interface Sante {
  name: string;
  version: string;
}

const PAGES: { id: Page; label: string }[] = [
  { id: "convertir", label: "Convertir" },
  { id: "formats", label: "Formats" },
  { id: "a-propos", label: "À propos" },
];

const pageDepuisAdresse = (): Page => {
  const id = window.location.hash.replace(/^#\/?/, "");
  return PAGES.some((p) => p.id === id) ? (id as Page) : "convertir";
};

export const App: React.FC = () => {
  const [page, setPage] = React.useState<Page>(pageDepuisAdresse);
  const [sante, setSante] = React.useState<Sante | null>(null);
  const [catalogue, setCatalogue] = React.useState<Catalogue | null>(null);
  const [erreur, setErreur] = React.useState<string | null>(null);

  React.useEffect(() => {
    const suivre = () => setPage(pageDepuisAdresse());
    window.addEventListener("hashchange", suivre);
    fetch("/health").then((r) => r.json()).then(setSante).catch(() => undefined);
    chargerCatalogue().then(setCatalogue).catch((e) => setErreur(e instanceof Error ? e.message : String(e)));
    return () => window.removeEventListener("hashchange", suivre);
  }, []);

  const nom = sante?.name ?? "ConvertHub";
  React.useEffect(() => { document.title = nom; }, [nom]);

  return (
    <div className="min-h-screen bg-bg text-ink-body">
      <header className="nn-appbar sticky top-0 z-10">
        <a className="nn-appbar-brand" href="#/">
          <img className="nn-appbar-icon" src="/icone.svg" alt="" />
          {nom}
        </a>
        <nav className="nn-appbar-nav" aria-label="Navigation principale">
          {PAGES.map((p) => (
            <a key={p.id} className="nn-appbar-tab" href={p.id === "convertir" ? "#/" : `#/${p.id}`}
              aria-current={page === p.id ? "page" : undefined}>
              {p.label}
            </a>
          ))}
        </nav>
        <div className="nn-appbar-tools">
          <BoutonTheme />
        </div>
      </header>

      <main className="mx-auto flex max-w-[1200px] flex-col gap-6 px-6 py-8">
        {erreur && <Alerte>{erreur}</Alerte>}
        {/* La page de conversion reste montée : changer d'onglet ne perd pas les fichiers déposés */}
        {catalogue && <div className={page === "convertir" ? "flex flex-col gap-6" : "hidden"}><Convertir catalogue={catalogue} /></div>}
        {catalogue && page === "formats" && <Formats catalogue={catalogue} />}
        {page === "a-propos" && <APropos sante={sante} catalogue={catalogue} />}
        {!catalogue && !erreur && page !== "a-propos" && <p className="m-0 text-sm text-ink-muted">Chargement…</p>}
      </main>
    </div>
  );
};

const BoutonTheme: React.FC = () => {
  const [sombre, setSombre] = React.useState(() => window.NightNavy?.current() === "dark");
  React.useEffect(() => {
    const suivre = () => setSombre(window.NightNavy.current() === "dark");
    document.documentElement.addEventListener("nn-themechange", suivre);
    return () => document.documentElement.removeEventListener("nn-themechange", suivre);
  }, []);
  return (
    <button type="button" className="nn-icon-btn" onClick={() => window.NightNavy.toggle()}
      aria-label={sombre ? "Passer en thème clair" : "Passer en thème sombre"} title="Changer de thème">
      {sombre ? (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      ) : (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        </svg>
      )}
    </button>
  );
};

const APropos: React.FC<{ sante: Sante | null; catalogue: Catalogue | null }> = ({ sante, catalogue }) => (
  <>
    <div className="nn-page-head">
      <div>
        <h1 className="nn-page-title">À propos</h1>
        <p className="nn-page-subtitle">Le convertisseur multiformat de la suite Studio Dock.</p>
      </div>
    </div>
    <div className="grid items-start gap-6 lg:grid-cols-2">
      <section aria-labelledby="titre-sait-faire" className="nn-card flex flex-col gap-3 p-6">
        <h2 id="titre-sait-faire" className="m-0 text-[17px] font-bold text-ink">Ce que fait ConvertHub</h2>
        <ul className="m-0 flex list-disc flex-col gap-2 pl-5 text-sm text-ink">
          <li>Documents Word, PDF, PowerPoint, Excel, HTML et schémas draw.io en Markdown, pour SpecGen et DocAnalyser.</li>
          <li>Schémas draw.io en projets Mapline : chaque page devient un Flow, une Arborescence ou une carte
            d'expérience (et l'inverse).</li>
          <li>Markdown et projets Mapline en document Word ou en page HTML, schémas Mermaid compris.</li>
          <li>Word et PowerPoint mis au modèle : le contenu remis dans les styles, en-têtes, masques et thème d'un modèle
            .dotx ou .potx, à partir de la page de votre choix.</li>
          <li>Tableaux CSV, Excel et JSON dans tous les sens ; images PNG, JPEG et WebP.</li>
        </ul>
        {catalogue && (
          <p className="m-0 text-[13px] text-ink-muted">
            {catalogue.cibles.length} conversions en tout : le détail par format et par app est sur la page{" "}
            <a className="text-accent underline-offset-2 hover:underline" href="#/formats">Formats</a>.
          </p>
        )}
      </section>
      <section aria-labelledby="titre-aide" className="nn-card flex flex-col gap-3 p-6">
        <h2 id="titre-aide" className="m-0 text-[17px] font-bold text-ink">Aide</h2>
        <ol className="m-0 flex list-decimal flex-col gap-2 pl-5 text-sm text-ink">
          {GUIDE.map(([titre, texte]) => <li key={titre}><span className="font-medium">{titre}.</span> <span className="text-ink-muted">{texte}</span></li>)}
        </ol>
        <dl className="m-0 flex flex-col gap-0.5 text-sm">
          <dt className="mt-2 font-medium text-ink">Un fichier est en échec ?</dt>
          <dd className="m-0 text-ink-muted">Le message dit quoi faire (fichier protégé, renommé, ancien format…) ; « Détails
            techniques » donne l'erreur exacte, à joindre si vous signalez un problème.</dd>
          <dt className="mt-2 font-medium text-ink">Mettre au modèle de l'entreprise ?</dt>
          <dd className="m-0 text-ink-muted">Choisissez « Word et PowerPoint à la charte », puis le modèle dans les options.
            Il est retenu sur ce poste pour la prochaine fois.</dd>
          <dt className="mt-2 font-medium text-ink">Une page draw.io mal reconnue ?</dt>
          <dd className="m-0 text-ink-muted">En Mapline, le compte rendu dit quel type a été donné à chaque page (Flow,
            Arborescence, carte d'expérience) et pourquoi.</dd>
        </dl>
      </section>
    </div>
    <dl className="nn-card m-0 grid gap-x-6 gap-y-3 p-6 text-sm sm:grid-cols-[180px_minmax(0,1fr)]">
      <dt className="text-ink-muted">Version</dt>
      <dd className="m-0 text-ink">{sante?.version ?? "…"}</dd>
      <dt className="text-ink-muted">Confidentialité</dt>
      <dd className="m-0 text-ink">
        Les fichiers sont convertis sur ce poste, par des règles fixes : pas d'IA, pas de connexion, rien n'est gardé
        après la conversion. Seul le modèle choisi est retenu, dans ce navigateur.
      </dd>
      <dt className="text-ink-muted">Origine</dt>
      <dd className="m-0 text-ink">
        Reprend la conversion en Markdown de SpecGen et le convertisseur draw.io → Mapline, et y ajoute Word, HTML,
        tableaux, images, cartes d'expérience et mise au modèle.
      </dd>
    </dl>
  </>
);
