/*
 * Aperçus des fichiers convertis, dessinés à partir du fichier lui-même : Markdown rendu (schémas Mermaid compris),
 * tableaux pour le CSV et le JSON, dessin des Flows et Arborescences Mapline et des pages draw.io, images.
 * Aucun HTML n'est injecté tel quel : React échappe tout, et les schémas Mermaid sont affichés comme des images.
 */
import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FichierConverti, Resultat, apercuOffice, blobDe, extensionDe, texteDe } from "./api";
import { t } from "./i18n";

const cadre = "mt-2 max-h-[520px] overflow-auto rounded-lg border border-line bg-surface p-4";

export const aUnApercu = (resultat: Resultat): boolean =>
  Boolean(resultat.apercu) || resultat.fichiers.some((f) => APERCUS.has(extensionDe(f.nom)) || OFFICE.has(extensionDe(f.nom))
    || f.type.startsWith("image/"));

const APERCUS = new Set([".md", ".csv", ".json", ".mapline", ".drawio"]);
const OFFICE = new Set([".docx", ".pptx"]);

export const Apercu: React.FC<{ resultat: Resultat }> = ({ resultat }) => {
  const fichier = resultat.fichiers.find((f) => APERCUS.has(extensionDe(f.nom)) || f.type.startsWith("image/"));
  if (!fichier) {
    // Word et PowerPoint : leur texte en Markdown, demandé au serveur à l'ouverture de l'aperçu
    const office = resultat.fichiers.find((f) => OFFICE.has(extensionDe(f.nom)));
    if (office) return <ApercuOffice fichier={office} />;
    return <Texte texte={resultat.apercu ?? ""} tronque={resultat.apercu_tronque} />;
  }
  const ext = extensionDe(fichier.nom);
  if (fichier.type.startsWith("image/")) return <ApercuImage fichier={fichier} />;
  return (
    <Garde texte={resultat.apercu}>
      {ext === ".md" ? <ApercuMarkdown texte={texteDe(fichier)} />
        : ext === ".csv" ? <ApercuCsv texte={texteDe(fichier)} />
        : ext === ".json" ? <ApercuJson texte={texteDe(fichier)} />
        : ext === ".mapline" ? <ApercuMapline texte={texteDe(fichier)} />
        : <ApercuDrawio texte={texteDe(fichier)} />}
    </Garde>
  );
};

/** Déjà calculés, pour ne pas les redemander en rouvrant l'aperçu. */
const textesOffice = new WeakMap<FichierConverti, string>();

const ApercuOffice: React.FC<{ fichier: FichierConverti }> = ({ fichier }) => {
  const [etat, setEtat] = React.useState<{ texte?: string; erreur?: string }>(() => ({ texte: textesOffice.get(fichier) }));
  React.useEffect(() => {
    if (textesOffice.has(fichier)) return;
    let actif = true;
    apercuOffice(fichier)
      .then((r) => {
        const texte = r.apercu + (r.apercu_tronque ? "\n\n…" : "");
        textesOffice.set(fichier, texte);
        if (actif) setEtat({ texte });
      })
      .catch((e: Error) => actif && setEtat({ erreur: e.message }));
    return () => { actif = false; };
  }, [fichier]);
  if (etat.erreur) return <Texte texte={etat.erreur} tronque={false} />;
  if (etat.texte === undefined) return <p className="mt-2 text-sm text-ink-muted">{t("Préparation de l'aperçu…")}</p>;
  return <Garde texte={etat.texte}><ApercuMarkdown texte={etat.texte} /></Garde>;
};

/** Si un aperçu dessiné échoue, on montre le texte brut plutôt qu'une page cassée. */
class Garde extends React.Component<{ texte: string | null; children: React.ReactNode }, { echec: boolean }> {
  state = { echec: false };
  static getDerivedStateFromError() { return { echec: true }; }
  render() {
    return this.state.echec ? <Texte texte={this.props.texte ?? t("Aperçu indisponible.")} tronque={false} /> : this.props.children;
  }
}

const Texte: React.FC<{ texte: string; tronque: boolean }> = ({ texte, tronque }) => (
  <pre className={`${cadre} m-0 whitespace-pre-wrap break-words bg-surface-2 font-mono text-[13px] text-ink-body`}>
    {texte}{tronque ? "\n…" : ""}
  </pre>
);

const ApercuImage: React.FC<{ fichier: FichierConverti }> = ({ fichier }) => {
  const [url, setUrl] = React.useState<string | null>(null);
  React.useEffect(() => {
    const u = URL.createObjectURL(blobDe(fichier));
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [fichier]);
  return url ? <img src={url} alt={t("Aperçu de {nom}", { nom: fichier.nom })} className="mt-2 max-h-[360px] max-w-full rounded-lg border border-line" /> : null;
};

/* ---------- Markdown et Mermaid ---------- */

const MAX_MD = 200_000;

const ApercuMarkdown: React.FC<{ texte: string }> = ({ texte }) => (
  <div className={`${cadre} apercu-md`}>
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        pre: ({ children }) => <>{children}</>,
        code: ({ className, children }) => {
          const code = String(children ?? "").replace(/\n$/, "");
          if (className === "language-mermaid") return <Mermaid code={code} />;
          if (className || code.includes("\n")) return <pre><code>{code}</code></pre>;
          return <code>{code}</code>;
        },
      }}
    >
      {texte.length > MAX_MD ? `${texte.slice(0, MAX_MD)}\n\n…` : texte}
    </ReactMarkdown>
  </div>
);

let numeroMermaid = 0;
let mermaidPret: Promise<typeof import("mermaid").default> | null = null;

const chargerMermaid = () => {
  mermaidPret ??= import("mermaid").then(({ default: mermaid }) => {
    mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: "neutral", flowchart: { htmlLabels: false } });
    return mermaid;
  });
  return mermaidPret;
};

/** Schéma Mermaid dessiné en image, sur fond blanc dans les deux thèmes (règle de la suite). */
const Mermaid: React.FC<{ code: string }> = ({ code }) => {
  const [svg, setSvg] = React.useState<string | null>(null);
  const [echec, setEchec] = React.useState(false);
  React.useEffect(() => {
    let actif = true;
    chargerMermaid()
      .then((m) => m.render(`apercu-mermaid-${++numeroMermaid}`, code))
      .then(({ svg: dessin }) => { if (actif) setSvg(dessin); })
      .catch(() => { if (actif) setEchec(true); });
    return () => { actif = false; };
  }, [code]);
  if (echec) {
    return (
      <div className="my-3">
        <p className="m-0 text-[13px] text-ink-muted">{t("Schéma Mermaid (non dessiné ici) :")}</p>
        <pre><code>{code}</code></pre>
      </div>
    );
  }
  if (!svg) return <p className="my-3 text-[13px] text-ink-muted">{t("Dessin du schéma…")}</p>;
  // Taille naturelle du dessin (sa viewBox), réduite si la place manque
  const largeur = Number(/viewBox="[\d.-]+ [\d.-]+ ([\d.]+)/.exec(svg)?.[1]) || undefined;
  return (
    <div className="my-3 overflow-auto rounded border border-line bg-white p-3">
      <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`} alt={t("Schéma Mermaid")} width={largeur} className="mx-auto block h-auto max-w-full" />
    </div>
  );
};

/* ---------- Tableaux ---------- */

const MAX_LIGNES = 50;

function lireCsv(texte: string): string[][] {
  const premiere = texte.split(/\r?\n/, 1)[0] ?? "";
  const compte = (c: string) => premiere.split(c).length;
  const sep = [";", ",", "\t"].sort((a, b) => compte(b) - compte(a))[0];
  const lignes: string[][] = [];
  let ligne: string[] = [], champ = "", guillemets = false;
  for (let i = 0; i < texte.length && lignes.length <= MAX_LIGNES; i++) {
    const c = texte[i];
    if (guillemets) {
      if (c === '"' && texte[i + 1] === '"') { champ += '"'; i++; }
      else if (c === '"') guillemets = false;
      else champ += c;
    } else if (c === '"') guillemets = true;
    else if (c === sep) { ligne.push(champ); champ = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && texte[i + 1] === "\n") i++;
      ligne.push(champ); lignes.push(ligne); ligne = []; champ = "";
    } else champ += c;
  }
  if (champ || ligne.length) { ligne.push(champ); lignes.push(ligne); }
  return lignes;
}

const Tableau: React.FC<{ entetes: string[]; lignes: string[][]; total: number }> = ({ entetes, lignes, total }) => (
  <div className={cadre}>
    <table className="apercu-tableau m-0">
      <thead><tr>{entetes.map((e, i) => <th key={i} scope="col">{e}</th>)}</tr></thead>
      <tbody>
        {lignes.map((l, i) => <tr key={i}>{entetes.map((_, j) => <td key={j}>{l[j] ?? ""}</td>)}</tr>)}
      </tbody>
    </table>
    {total > lignes.length && <p className="m-0 mt-2 text-[13px] text-ink-muted">{t("{n} premières lignes sur {total}.", { n: lignes.length, total })}</p>}
  </div>
);

const ApercuCsv: React.FC<{ texte: string }> = ({ texte }) => {
  const [entetes = [], ...lignes] = lireCsv(texte);
  const total = texte.split(/\r?\n/).filter(Boolean).length - 1;
  return <Tableau entetes={entetes} lignes={lignes.slice(0, MAX_LIGNES)} total={Math.max(total, lignes.length)} />;
};

const enTexte = (v: unknown): string => (v === null || v === undefined ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));

const ApercuJson: React.FC<{ texte: string }> = ({ texte }) => {
  const donnees: unknown = JSON.parse(texte);
  const liste = Array.isArray(donnees) ? donnees : null;
  if (liste && liste.length && liste.every((x) => x && typeof x === "object" && !Array.isArray(x))) {
    const cles = [...new Set(liste.flatMap((x) => Object.keys(x as object)))].slice(0, 12);
    const lignes = liste.slice(0, MAX_LIGNES).map((x) => cles.map((k) => enTexte((x as Record<string, unknown>)[k])));
    return <Tableau entetes={cles} lignes={lignes} total={liste.length} />;
  }
  const joli = JSON.stringify(donnees, null, 2);
  return <Texte texte={joli.length > 30_000 ? joli.slice(0, 30_000) : joli} tronque={joli.length > 30_000} />;
};

/* ---------- Dessins de schémas (Mapline, draw.io) ---------- */

interface Boite { id: string; x: number; y: number; w: number; h: number; texte: string; forme: "rect" | "losange" | "ovale" | "texte" }
interface Lien { de: string; vers: string; texte: string; pointilles: boolean }

/** Le point où le segment centre→centre sort de la boîte. */
function bord(b: Boite, versX: number, versY: number): [number, number] {
  const cx = b.x + b.w / 2, cy = b.y + b.h / 2, dx = versX - cx, dy = versY - cy;
  if (!dx && !dy) return [cx, cy];
  const t = Math.min(dx ? b.w / 2 / Math.abs(dx) : Infinity, dy ? b.h / 2 / Math.abs(dy) : Infinity);
  return [cx + dx * t, cy + dy * t];
}

const coupe = (texte: string, n: number) => (texte.length > n ? `${texte.slice(0, n - 1)}…` : texte);

const Schema: React.FC<{ boites: Boite[]; liens: Lien[]; titre: string }> = ({ boites, liens, titre }) => {
  const parId = new Map(boites.map((b) => [b.id, b]));
  if (!boites.length) return <p className="m-0 text-[13px] text-ink-muted">{t("Page vide.")}</p>;
  const x0 = Math.min(...boites.map((b) => b.x)) - 20, y0 = Math.min(...boites.map((b) => b.y)) - 20;
  const x1 = Math.max(...boites.map((b) => b.x + b.w)) + 20, y1 = Math.max(...boites.map((b) => b.y + b.h)) + 20;
  const largeur = x1 - x0;
  return (
    <svg viewBox={`${x0} ${y0} ${largeur} ${y1 - y0}`} role="img" aria-label={titre}
      className="block h-auto" style={{ width: Math.min(largeur, 900), maxWidth: "100%" }}>
      <defs>
        <marker id="apercu-fleche" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0 0 10 5 0 10z" className="fill-ink-muted" />
        </marker>
      </defs>
      {liens.map((l, i) => {
        const a = parId.get(l.de), b = parId.get(l.vers);
        if (!a || !b) return null;
        const [ax, ay] = bord(a, b.x + b.w / 2, b.y + b.h / 2);
        const [bx, by] = bord(b, a.x + a.w / 2, a.y + a.h / 2);
        return (
          <g key={i}>
            <line x1={ax} y1={ay} x2={bx} y2={by} className="stroke-ink-muted" strokeWidth={1.5}
              strokeDasharray={l.pointilles ? "5 4" : undefined} markerEnd="url(#apercu-fleche)" />
            {l.texte && <text x={(ax + bx) / 2} y={(ay + by) / 2 - 4} textAnchor="middle" fontSize={11} className="fill-ink-muted">{coupe(l.texte, 24)}</text>}
          </g>
        );
      })}
      {boites.map((b) => {
        const cx = b.x + b.w / 2, cy = b.y + b.h / 2;
        const lignes = b.texte.split("\n").filter(Boolean).slice(0, 3);
        const forme = b.forme === "losange"
          ? <path d={`M${cx} ${b.y}L${b.x + b.w} ${cy}L${cx} ${b.y + b.h}L${b.x} ${cy}Z`} className="fill-accent-softer stroke-accent" strokeWidth={1.5} />
          : b.forme === "ovale"
            ? <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={b.h / 2} className="fill-surface-3 stroke-line-strong" strokeWidth={1.5} />
            : b.forme === "rect"
              ? <rect x={b.x} y={b.y} width={b.w} height={b.h} rx={8} className="fill-surface stroke-line-strong" strokeWidth={1.5} />
              : null;
        return (
          <g key={b.id}>
            {forme}
            <text x={cx} y={cy - ((lignes.length - 1) * 14) / 2} textAnchor="middle" dominantBaseline="middle" fontSize={12} className="fill-ink">
              {lignes.map((t, i) => <tspan key={i} x={cx} dy={i ? 14 : 0}>{coupe(t, Math.max(8, Math.round(b.w / 7)))}</tspan>)}
            </text>
          </g>
        );
      })}
    </svg>
  );
};

/* Mapline */

interface Ecran { name?: string; status?: string; children?: Ecran[] }

// Libellés en français : traduits à l'affichage
const STATUTS: Record<string, string> = { existing: "existant", new: "à créer", redo: "à refaire" };

const Arbre: React.FC<{ ecrans: Ecran[] }> = ({ ecrans }) => (
  <ul className="m-0 flex list-none flex-col gap-1 border-l border-line pl-4">
    {ecrans.map((e, i) => (
      <li key={i} className="flex flex-col gap-1">
        <span className="text-sm text-ink">
          {e.name || t("Sans nom")}
          {e.status && STATUTS[e.status] && <span className="nn-chip ml-2">{t(STATUTS[e.status])}</span>}
        </span>
        {e.children?.length ? <Arbre ecrans={e.children} /> : null}
      </li>
    ))}
  </ul>
);

// Libellés en français : traduits à l'affichage
const TYPES_DOC: Record<string, string> = {
  flow: "Flow", sitemap: "Arborescence", "mission-map": "Carte d'expérience", persona: "Fiche persona", "persona-links": "Liens personas",
};

/** Carte d'expérience : les phases et les étapes en tête, une ligne par persona, les cartes de chaque case. */
const CarteMapline: React.FC<{ carte: any }> = ({ carte }) => {
  const etapes: { id: string; title: string; slots: string[] }[] = carte.steps ?? [];
  const personas: { id: string; name: string; role?: string; system?: boolean }[] = carte.personas ?? [];
  const phases: { title: string; span: number }[] = carte.phases ?? [];
  const activites: Record<string, { text?: string; kind?: string }> = carte.activities ?? {};
  const colonnes = etapes.flatMap((e) => (e.slots.length ? e.slots : [`${e.id}-0`]).map((slot) => ({ etape: e, slot })));
  const largeur = (e: { slots: string[] }) => Math.max(1, e.slots.length);
  const cartes = (personaId: string, slot: string) => {
    const cle = `${personaId}:${slot}`;
    return Object.keys(activites).filter((k) => k === cle || k.startsWith(`${cle}:b`)).sort().map((k) => activites[k]);
  };
  let debut = 0;
  return (
    <div className="flex flex-col gap-2">
      {carte.objective && <p className="m-0 text-[13px] text-ink-body"><span className="font-bold text-ink">{t("Objectif :")}</span> {carte.objective}</p>}
      <div className="overflow-auto">
        <table className="apercu-tableau m-0">
          <thead>
            {phases.some((p) => p.title) && (
              <tr>
                <th scope="col" />
                {phases.map((p, i) => {
                  const span = etapes.slice(debut, debut + p.span).reduce((n, e) => n + largeur(e), 0);
                  debut += p.span;
                  return <th key={i} scope="colgroup" colSpan={span || 1}>{p.title}</th>;
                })}
              </tr>
            )}
            <tr>
              <th scope="col" />
              {etapes.map((e) => <th key={e.id} scope="col" colSpan={largeur(e)}>{e.title}</th>)}
            </tr>
          </thead>
          <tbody>
            {personas.map((p) => (
              <tr key={p.id}>
                <th scope="row">{p.name || "Persona"}{p.system && <span className="block text-[12px] font-normal text-ink-subtle">{t("Logiciel")}</span>}{p.role && <span className="block font-normal text-ink-muted">{p.role}</span>}</th>
                {colonnes.map(({ slot }) => (
                  <td key={slot}>
                    {cartes(p.id, slot).map((a, i) => (
                      <span key={i} className="block">
                        {i > 0 && <span className="block text-[12px] text-ink-subtle">{t("ou")}</span>}
                        {a.kind === "choice" ? "◇ " : ""}{a.text}
                      </span>
                    ))}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

const ApercuMapline: React.FC<{ texte: string }> = ({ texte }) => {
  const projet = JSON.parse(texte) as { docs?: { kind?: string; name?: string; flow?: any; sitemap?: any; map?: any }[] };
  const docs = projet.docs ?? [];
  return (
    <div className={`${cadre} flex flex-col gap-5`}>
      {docs.map((d, i) => (
        <section key={i} className="flex flex-col gap-2">
          <h4 className="m-0 text-sm font-bold text-ink">
            {TYPES_DOC[d.kind ?? ""] ? t(TYPES_DOC[d.kind ?? ""]) : t("Document")} {t("« {nom} »", { nom: d.name || t("sans nom") })}
          </h4>
          {d.kind === "flow" && d.flow ? <FlowMapline flow={d.flow} nom={d.name ?? ""} />
            : d.kind === "sitemap" && d.sitemap ? (
              <>
                <Arbre ecrans={d.sitemap.roots ?? []} />
                {d.sitemap.globals?.length ? (
                  <p className="m-0 text-[13px] text-ink-muted">{t("Accessibles partout :")} {d.sitemap.globals.map((g: Ecran) => g.name).join(", ")}</p>
                ) : null}
              </>
            ) : d.kind === "mission-map" && d.map ? <CarteMapline carte={d.map} />
            : <p className="m-0 text-[13px] text-ink-muted">{t("Pas d'aperçu pour ce type de document.")}</p>}
        </section>
      ))}
    </div>
  );
};

const FlowMapline: React.FC<{ flow: { nodes?: any[]; links?: any[] }; nom: string }> = ({ flow, nom }) => {
  const boites: Boite[] = (flow.nodes ?? []).map((n) => {
    const losange = n.kind === "choice", ovale = n.kind === "start" || n.kind === "end";
    const w = losange ? 120 : 140, h = losange ? 76 : ovale ? 44 : 56;
    return { id: n.id, x: (n.col ?? 0) * 180 + (180 - w) / 2, y: (n.row ?? 0) * 120 + (120 - h) / 2, w, h,
      texte: n.text || (n.kind === "start" ? t("Début") : n.kind === "end" ? t("Fin") : ""), forme: losange ? "losange" : ovale ? "ovale" : "rect" };
  });
  const liens: Lien[] = (flow.links ?? []).map((l) => ({ de: l.from, vers: l.to, texte: l.label ?? "", pointilles: Boolean(l.style) }));
  return <Schema boites={boites} liens={liens} titre={`Flow ${nom}`} />;
};

/* draw.io */

const texteEtiquette = (valeur: string): string => {
  if (!/[<&]/.test(valeur)) return valeur;
  const html = valeur.replace(/<br\s*\/?>/gi, "\n").replace(/<\/(div|p)>/gi, "\n");
  return (new DOMParser().parseFromString(html, "text/html").body.textContent ?? "").replace(/\n{2,}/g, "\n").trim();
};

async function decompresser(contenu: string): Promise<string> {
  const octets = Uint8Array.from(atob(contenu.trim()), (c) => c.charCodeAt(0));
  const flux = new Blob([octets]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return decodeURIComponent(await new Response(flux).text());
}

interface PageDrawio { nom: string; boites: Boite[]; liens: Lien[] }

function lirePage(nom: string, modele: Element): PageDrawio {
  const cellules = [...modele.querySelectorAll("mxCell")];
  const origine = new Map<string, [number, number]>();
  const boites: Boite[] = [], liens: Lien[] = [];
  for (const c of cellules) {
    const id = c.getAttribute("id") ?? c.parentElement?.getAttribute("id") ?? "";
    const valeur = c.getAttribute("value") ?? c.parentElement?.getAttribute("label") ?? "";
    const style = c.getAttribute("style") ?? "";
    if (c.getAttribute("vertex") === "1") {
      const g = c.querySelector("mxGeometry");
      if (!g || g.getAttribute("relative") === "1") continue;
      const [px, py] = origine.get(c.getAttribute("parent") ?? "") ?? [0, 0];
      const x = px + Number(g.getAttribute("x") ?? 0), y = py + Number(g.getAttribute("y") ?? 0);
      origine.set(id, [x, y]);
      const forme = /(^|;)text;/.test(style) || style.startsWith("text;") ? "texte"
        : /rhombus/.test(style) ? "losange" : /ellipse|terminator/.test(style) ? "ovale" : "rect";
      boites.push({ id, x, y, w: Number(g.getAttribute("width") ?? 120), h: Number(g.getAttribute("height") ?? 60), texte: texteEtiquette(valeur), forme });
    } else if (c.getAttribute("edge") === "1") {
      liens.push({ de: c.getAttribute("source") ?? "", vers: c.getAttribute("target") ?? "", texte: texteEtiquette(valeur), pointilles: /dashed=1/.test(style) });
    }
  }
  return { nom, boites, liens };
}

const ApercuDrawio: React.FC<{ texte: string }> = ({ texte }) => {
  const [pages, setPages] = React.useState<PageDrawio[] | null>(null);
  const [echec, setEchec] = React.useState(false);
  React.useEffect(() => {
    let actif = true;
    (async () => {
      const doc = new DOMParser().parseFromString(texte, "application/xml");
      const diagrammes = [...doc.querySelectorAll("diagram")];
      const lues: PageDrawio[] = [];
      for (const [i, d] of diagrammes.entries()) {
        let modele = d.querySelector("mxGraphModel");
        if (!modele && d.textContent?.trim()) {
          modele = new DOMParser().parseFromString(await decompresser(d.textContent), "application/xml").querySelector("mxGraphModel");
        }
        if (modele) lues.push(lirePage(d.getAttribute("name") || t("Page {n}", { n: i + 1 }), modele));
      }
      if (!diagrammes.length && doc.querySelector("mxGraphModel")) lues.push(lirePage(t("Page {n}", { n: 1 }), doc.querySelector("mxGraphModel")!));
      if (actif) setPages(lues);
    })().catch(() => { if (actif) setEchec(true); });
    return () => { actif = false; };
  }, [texte]);
  if (echec) return <p className="m-0 mt-2 text-[13px] text-ink-muted">{t("Aperçu du schéma indisponible : ouvrez le fichier dans draw.io.")}</p>;
  if (!pages) return <p className="m-0 mt-2 text-[13px] text-ink-muted">{t("Dessin du schéma…")}</p>;
  return (
    <div className={`${cadre} flex flex-col gap-5`}>
      {pages.slice(0, 6).map((p, i) => (
        <section key={i} className="flex flex-col gap-2">
          <h4 className="m-0 text-sm font-bold text-ink">{t("Page « {nom} »", { nom: p.nom })}</h4>
          <Schema boites={p.boites} liens={p.liens} titre={t("Page {nom}", { nom: p.nom })} />
        </section>
      ))}
      {pages.length > 6 && <p className="m-0 text-[13px] text-ink-muted">{t("… et {n} autres pages.", { n: pages.length - 6 })}</p>}
    </div>
  );
};
