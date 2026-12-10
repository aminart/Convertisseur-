import React from "react";
import { Catalogue, chargerCatalogue } from "./api";
import { Alerte, Convertir } from "./Convertir";
import { Formats } from "./Formats";
import { Langue, changerLangue, t, useLangue } from "./i18n";

/*
 * En-tête commun de la suite (nn-appbar) et ses trois zones dans cet ordre ; titre de page (nn-page-head) ; jetons
 * Night Navy. Seule l'icône de l'app a sa couleur propre.
 */

type Page = "convertir" | "modele" | "formats";

interface Sante {
  name: string;
  version: string;
}

// Libellés en français : traduits à l'affichage
const PAGES: { id: Page; label: string }[] = [
  { id: "convertir", label: "Convertir" },
  { id: "modele", label: "Mettre au modèle" },
  { id: "formats", label: "Formats" },
];

const pageDepuisAdresse = (): Page => {
  const id = window.location.hash.replace(/^#\/?/, "");
  return PAGES.some((p) => p.id === id) ? (id as Page) : "convertir";
};

export const App: React.FC = () => {
  const langue = useLangue();
  const [page, setPage] = React.useState<Page>(pageDepuisAdresse);
  const [sante, setSante] = React.useState<Sante | null>(null);
  const [catalogue, setCatalogue] = React.useState<Catalogue | null>(null);
  const [erreur, setErreur] = React.useState<string | null>(null);

  React.useEffect(() => {
    const suivre = () => setPage(pageDepuisAdresse());
    window.addEventListener("hashchange", suivre);
    fetch("/health").then((r) => r.json()).then(setSante).catch(() => undefined);
    return () => window.removeEventListener("hashchange", suivre);
  }, []);
  // Le catalogue (noms, options, aides) vient du serveur dans la langue choisie ; l'ancien reste affiché en attendant
  React.useEffect(() => {
    let actif = true;
    setErreur(null);
    chargerCatalogue()
      .then((c) => { if (actif) setCatalogue(c); })
      .catch((e) => { if (actif) setErreur(e instanceof Error ? e.message : String(e)); });
    return () => { actif = false; };
  }, [langue]);

  const nom = sante?.name ?? "ConvertHub";
  React.useEffect(() => { document.title = nom; }, [nom]);

  return (
    <div className="min-h-screen bg-bg text-ink-body">
      <header className="nn-appbar sticky top-0 z-10">
        <a className="nn-appbar-brand" href="#/">
          <img className="nn-appbar-icon" src="/icone.svg" alt="" />
          {nom}
        </a>
        <nav className="nn-appbar-nav" aria-label={t("Navigation principale")}>
          {PAGES.map((p) => (
            <a key={p.id} className="nn-appbar-tab" href={p.id === "convertir" ? "#/" : `#/${p.id}`}
              aria-current={page === p.id ? "page" : undefined}>
              {t(p.label)}
            </a>
          ))}
        </nav>
        <div className="nn-appbar-tools">
          <BoutonLangue langue={langue} />
          <BoutonTheme />
        </div>
      </header>

      <main className="mx-auto flex max-w-[1200px] flex-col gap-6 px-6 py-8">
        {erreur && <Alerte>{erreur}</Alerte>}
        {/* Les deux sections restent montées : changer d'onglet ne perd pas les fichiers déposés */}
        {catalogue && <div className={page === "convertir" ? "flex flex-col gap-6" : "hidden"}><Convertir catalogue={catalogue} section="convertir" /></div>}
        {catalogue && <div className={page === "modele" ? "flex flex-col gap-6" : "hidden"}><Convertir catalogue={catalogue} section="modele" /></div>}
        {catalogue && page === "formats" && <Formats catalogue={catalogue} />}
        {!catalogue && !erreur && <p className="m-0 text-sm text-ink-muted">{t("Chargement…")}</p>}
      </main>
    </div>
  );
};

/** FR / EN : affiche l'autre langue, celle qu'on obtient en cliquant. */
const BoutonLangue: React.FC<{ langue: Langue }> = ({ langue }) => {
  const autre: Langue = langue === "fr" ? "en" : "fr";
  return (
    <button type="button" className="nn-icon-btn text-[13px] font-bold" lang={autre} onClick={() => changerLangue(autre)}
      aria-label={autre === "en" ? "Switch to English" : "Passer en français"} title={autre === "en" ? "English" : "Français"}>
      {autre.toUpperCase()}
    </button>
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
      aria-label={sombre ? t("Passer en thème clair") : t("Passer en thème sombre")} title={t("Changer de thème")}>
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
