import React from "react";
import { Catalogue, chargerCatalogue } from "./api";
import { Alerte, Convertir } from "./Convertir";
import { Formats } from "./Formats";

/*
 * En-tête commun de la suite (nn-appbar) et ses trois zones dans cet ordre ; titre de page (nn-page-head) ; jetons
 * Night Navy. Seule l'icône de l'app a sa couleur propre.
 */

type Page = "convertir" | "modele" | "formats" | "a-propos";

interface Sante {
  name: string;
  version: string;
}

const PAGES: { id: Page; label: string }[] = [
  { id: "convertir", label: "Convertir" },
  { id: "modele", label: "Mettre au modèle" },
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
        {/* Les deux sections restent montées : changer d'onglet ne perd pas les fichiers déposés */}
        {catalogue && <div className={page === "convertir" ? "flex flex-col gap-6" : "hidden"}><Convertir catalogue={catalogue} section="convertir" /></div>}
        {catalogue && <div className={page === "modele" ? "flex flex-col gap-6" : "hidden"}><Convertir catalogue={catalogue} section="modele" /></div>}
        {catalogue && page === "formats" && <Formats catalogue={catalogue} />}
        {page === "a-propos" && <APropos sante={sante} />}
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

const APropos: React.FC<{ sante: Sante | null }> = ({ sante }) => (
  <>
    <div className="nn-page-head">
      <div>
        <h1 className="nn-page-title">À propos</h1>
        <p className="nn-page-subtitle">Le convertisseur de la suite Studio Dock.</p>
      </div>
    </div>
    <dl className="nn-card m-0 grid gap-x-6 gap-y-3 p-6 text-sm sm:grid-cols-[160px_minmax(0,1fr)]">
      <dt className="text-ink-muted">Convertir</dt>
      <dd className="m-0 text-ink">Documents, schémas draw.io, projets Mapline, tableaux et images, pour les apps de la suite
        ou vers le format de votre choix (<a className="text-accent underline-offset-2 hover:underline" href="#/formats">liste</a>).</dd>
      <dt className="text-ink-muted">Mettre au modèle</dt>
      <dd className="m-0 text-ink">Vos Word et PowerPoint dans le modèle de l'entreprise (.dotx, .potx).</dd>
      <dt className="text-ink-muted">Confidentialité</dt>
      <dd className="m-0 text-ink">Tout se fait sur ce poste, sans IA ni connexion. Rien n'est gardé, sauf les modèles choisis.</dd>
      <dt className="text-ink-muted">Version</dt>
      <dd className="m-0 text-ink">{sante?.version ?? "…"}</dd>
    </dl>
  </>
);
