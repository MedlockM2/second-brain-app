// Builds ../code.html: the library row's cover when a media has no picture,
// as it is today and along four directions, on the same six rows.
// Usage (from the repository root): node mobile-design-mockups/vignette_sans_image/_build/build.mjs
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SYMBOLS = readFileSync(join(HERE, "ionicons-symbols.html"), "utf8");

// Same tokens as mobile/src/constants/theme.ts (light palette, then the dark
// container of each family, used here as the family's deep ink).
const T = {
  surfaceLow: "#f7f3f0",
  surfaceHigh: "#ebe7e5",
  textMain: "#2b2d42",
  textMuted: "#8d99ae",
  textSubtle: "#5c6880",
  primary: "#ffcb05",
};
const FAMILY = {
  article: { fill: "#c1ebec", ink: "#0b4f51" },
  audio: { fill: "#d4e9d2", ink: "#275029" },
  video: { fill: "#ffdad6", ink: "#93000a" },
  text: { fill: "#ebe7e5", ink: "#5c6880" },
};

// The six rows: what the dev library holds without a picture, plus one row
// with a real cover so the coverless ones are judged next to a picture.
const ROWS = [
  {
    id: "voice",
    family: "audio",
    badge: "AUDIO",
    age: "il y a 2 h",
    title: "Idées pour le week-end à Saint-Malo",
    subtitle: "",
    glyphNow: "musical-notes-outline",
    glyphNew: "mic",
    duration: "2:47",
    seed: 7,
  },
  {
    id: "lemonde",
    family: "article",
    badge: "ARTICLE",
    age: "il y a 5 h",
    title: "La BCE maintient ses taux directeurs pour le troisième mois",
    subtitle: "lemonde.fr",
    glyphNow: "document-text-outline",
    glyphNew: "newspaper",
    site: { name: "Le Monde", icon: "lemonde" },
  },
  {
    id: "youtube",
    family: "video",
    badge: "VIDÉO",
    age: "hier",
    title: "Comment fonctionne un transformeur ?",
    subtitle: "3Blue1Brown",
    cover: "linear-gradient(135deg,#1d2b53 0%,#3b5ba5 45%,#f4b860 100%)",
  },
  {
    id: "note",
    family: "text",
    badge: "TEXTE",
    age: "hier",
    title: "Liste de lectures pour 2027",
    subtitle: "",
    glyphNow: "text-outline",
    glyphNew: "reader",
    noteText: "Le Mythe de Sisyphe — Camus. Sapiens — Harari. La Horde du Contrevent — Damasio. Relire Montaigne, livre III.",
  },
  {
    id: "reddit",
    family: "article",
    badge: "ARTICLE",
    age: "il y a 3 j",
    title: "What's the best way to learn Rust in 2026?",
    subtitle: "reddit.com",
    glyphNow: "document-text-outline",
    glyphNew: "newspaper",
    site: { name: "r/rust", icon: "reddit" },
  },
  {
    id: "whatsapp",
    family: "audio",
    badge: "AUDIO",
    age: "il y a 4 j",
    title: "Message vocal — 22 nov.",
    subtitle: "",
    glyphNow: "musical-notes-outline",
    glyphNew: "mic",
    duration: "0:38",
    seed: 3,
  },
];

const icon = (name, size, color, extra = "") =>
  `<svg class="ic" width="${size}" height="${size}" style="color:${color};${extra}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// --- Covers, one function per direction ------------------------------------

const photo = (row) => `<div class="cover" style="background:${row.cover}"></div>`;

function coverNow(row) {
  if (row.cover) return photo(row);
  return `<div class="cover" style="background:${T.surfaceLow}">${icon(row.glyphNow, 28, T.textMuted)}</div>`;
}

function coverTint(row) {
  if (row.cover) return photo(row);
  const f = FAMILY[row.family];
  return `<div class="cover" style="background:${f.fill}">${icon(row.glyphNew, 30, f.ink)}</div>`;
}

// A stand-in for the icon a site declares (`apple-touch-icon`), not the real
// one: the mockup loads nothing from the network.
const SITE_ICONS = {
  lemonde: `<span class="siteicon" style="background:#111;color:#fff;font-family:'Times New Roman',serif;font-weight:700;font-size:22px">M</span>`,
  reddit: `<span class="siteicon round" style="background:#ff4500;color:#fff;font-weight:800;font-size:19px">r</span>`,
};

function coverSite(row) {
  if (row.site) {
    const f = FAMILY[row.family];
    return `<div class="cover" style="background:${f.fill}">${SITE_ICONS[row.site.icon]}</div>`;
  }
  return coverTint(row);
}

// The initial of the title, set very large in a serif and cropped by the
// frame, on the family's tint: an illuminated initial.
function coverInitial(row) {
  if (row.cover) return photo(row);
  const f = FAMILY[row.family];
  const letter = row.title.trim()[0].toUpperCase();
  return `<div class="cover initial" style="background:${f.fill}">
    <span class="lettrine" style="color:${f.ink}">${letter}</span>
    ${icon(row.glyphNew, 15, f.ink, "position:absolute;top:8px;right:8px;opacity:.85")}
  </div>`;
}

// Bars of a waveform. In the real thing they come from the audio file (peaks
// measured once, at transcription); here a fixed seed stands in for them.
function waveform(seed, ink) {
  let x = seed * 9301 + 49297;
  const rnd = () => ((x = (x * 9301 + 49297) % 233280) / 233280);
  const n = 26;
  const bars = [];
  for (let i = 0; i < n; i++) {
    const env = Math.sin((Math.PI * (i + 0.5)) / n) * 0.55 + 0.45;
    const h = Math.max(3, Math.round((0.25 + rnd() * 0.75) * env * 30));
    bars.push(`<i style="height:${h}px;background:${ink}"></i>`);
  }
  return `<div class="wave">${bars.join("")}</div>`;
}

// What the media is made of, drawn as its cover: the sound of a voice note,
// the first words of a note, the top of the page an article was read from.
function coverContent(row) {
  if (row.cover) return photo(row);
  const f = FAMILY[row.family];
  if (row.duration) {
    return `<div class="cover" style="background:${f.fill}">
      ${waveform(row.seed, f.ink)}
      <span class="dur" style="color:${f.ink}">${row.duration}</span>
    </div>`;
  }
  if (row.noteText) {
    return `<div class="cover paper"><p>${row.noteText}</p></div>`;
  }
  if (row.id === "lemonde") {
    return `<div class="cover page">
      <div class="pg-mast">Le Monde</div>
      <div class="pg-h">La BCE maintient ses taux directeurs pour le troisième mois</div>
      <div class="pg-l" style="width:92%"></div><div class="pg-l" style="width:84%"></div><div class="pg-l" style="width:88%"></div>
    </div>`;
  }
  if (row.id === "reddit") {
    return `<div class="cover page">
      <div class="pg-bar"><span class="pg-dot"></span><span class="pg-sub">r/rust</span></div>
      <div class="pg-h">What's the best way to learn Rust in 2026?</div>
      <div class="pg-l" style="width:90%"></div><div class="pg-l" style="width:70%"></div>
    </div>`;
  }
  return coverTint(row);
}

// --- Row and columns --------------------------------------------------------

function rowHtml(row, cover) {
  const f = FAMILY[row.family];
  return `<div class="card">
    <div class="content">
      ${cover(row)}
      <div class="text">
        <div class="meta"><span class="badge" style="background:${f.fill}">${row.badge}</span><span class="age">${row.age}</span></div>
        <div class="title">${row.title}</div>
        ${row.subtitle ? `<div class="sub">${row.subtitle}</div>` : ""}
      </div>
    </div>
  </div>`;
}

const COLUMNS = [
  {
    key: "now",
    tag: "Aujourd'hui",
    tagClass: "tag-now",
    name: "Glyphe gris sur fond gris",
    lines: [
      "Toutes les lignes sans image se ressemblent, et le glyphe gris-bleu sur gris chaud se lit mal.",
      "Une note vocale porte des notes de musique ; un texte, le « Aa » d'un outil de mise en forme.",
    ],
    cover: coverNow,
  },
  {
    key: "A",
    tag: "Simple · A",
    tagClass: "tag-simple",
    name: "La couleur du type",
    lines: [
      "Le fond prend la teinte du badge du type, le glyphe plein prend l'encre foncée de la même famille (déjà dans le thème : c'est la teinte du mode sombre).",
      "Glyphes corrigés : micro pour l'audio, journal pour l'article, page pour le texte.",
    ],
    cost: "App + web uniquement : la table des glyphes et les endroits qui dessinent le repli. Aucun backend.",
    cover: coverTint,
  },
  {
    key: "B",
    tag: "Simple · B",
    tagClass: "tag-simple",
    name: "A + l'icône du site",
    lines: [
      "Pour un article ou un lien, l'icône que le site déclare (apple-touch-icon) remplace le glyphe : Le Monde, Reddit, LinkedIn se reconnaissent d'un coup d'œil.",
      "Les autres types restent comme en A.",
    ],
    cost: "A + l'icône récupérée à l'import, stockée comme une image de couverture.",
    cover: coverSite,
  },
  {
    key: "C",
    tag: "Disruptif · C",
    tagClass: "tag-bold",
    name: "Lettrine enluminée",
    lines: [
      "L'initiale du titre en très grand, en serif, posée sur le bord du cadre, sur la teinte du type ; le glyphe passe en petit dans le coin.",
      "Chaque ligne devient différente, et c'est le « Illuminated Archive » du design system pris au mot.",
    ],
    cost: "App + web seulement. Limite : les titres génériques (« Message vocal — … ») partagent leur lettre.",
    cover: coverInitial,
  },
  {
    key: "D",
    tag: "Disruptif · D",
    tagClass: "tag-bold",
    name: "Le contenu comme image",
    lines: [
      "La vignette montre la matière du média : la forme d'onde réelle et la durée d'un audio, les premiers mots d'une note, le haut de la page d'un article.",
      "Plus rien n'est « sans image ».",
    ],
    cost: "Backend : pics audio mesurés à la transcription, capture de la page par le rendu Chromium déjà en place, premiers mots de la note dans la liste.",
    cover: coverContent,
  },
];

function columnHtml(col) {
  return `<section class="col">
    <header>
      <span class="tag ${col.tagClass}">${col.tag}</span>
      <h2>${col.name}</h2>
      ${col.lines.map((l) => `<p>${l}</p>`).join("")}
      ${col.cost ? `<p class="cost">${col.cost}</p>` : ""}
    </header>
    <div class="phone">${ROWS.map((r) => rowHtml(r, col.cover)).join("")}</div>
  </section>`;
}

const html = `<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Vignette sans image — pistes</title>
<!--
  Généré par _build/build.mjs : ne pas éditer à la main.
  Maquette autonome : ni <link>, ni <script>, ni <img>, aucune requête réseau.
  Glyphes Ionicons extraits de la fonte embarquée par l'app
  (@expo/vector-icons, Ionicons.ttf) via fontTools, comme les autres maquettes.
  Couleurs, rayons, espacements et géométrie de la ligne recopiés de
  mobile/src/constants/theme.ts et mobile/src/components/MediaListCard.tsx.
  Les images (YouTube) sont des dégradés CSS ; les icônes de site de la piste B
  sont des substituts dessinés, pas les vraies.
-->
<style>
  :root {
    --background: #fcf9f6;
    --surface: #ffffff;
    --text-main: ${T.textMain};
    --text-muted: ${T.textMuted};
    --text-subtle: ${T.textSubtle};
    --primary: ${T.primary};
    --shadow-soft: 0 8px 24px rgba(43, 45, 66, 0.04);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: #efebe7;
    color: var(--text-main);
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .ic { display: block; fill: currentColor; }
  .page-head { max-width: 1100px; padding: 32px 32px 8px; }
  .page-head h1 { font-size: 28px; letter-spacing: -0.5px; margin: 0 0 8px; }
  .page-head p { font-size: 15px; line-height: 1.55; color: var(--text-subtle); margin: 0 0 6px; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, 390px);
    gap: 28px;
    padding: 24px 32px 48px;
    align-items: start;
  }
  .col header { padding: 0 4px 14px; min-height: 232px; }
  .col h2 { font-size: 19px; margin: 8px 0 8px; letter-spacing: -0.2px; }
  .col p { font-size: 13.5px; line-height: 1.5; color: var(--text-subtle); margin: 0 0 6px; }
  .col p.cost { color: var(--text-main); font-weight: 600; }
  .tag { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: .6px; text-transform: uppercase; padding: 3px 8px; border-radius: 999px; }
  .tag-now { background: #e3dfdc; color: var(--text-subtle); }
  .tag-simple { background: #d4e9d2; color: #275029; }
  .tag-bold { background: var(--primary); color: #1c1b1a; }

  /* --- The phone: the Library list, at 390pt --- */
  .phone { width: 390px; background: var(--background); border-radius: 28px; padding: 16px 0 0; box-shadow: 0 1px 0 rgba(0,0,0,.04), 0 12px 32px rgba(43,45,66,.08); overflow: hidden; }
  .card {
    background: var(--surface);
    border-radius: 16px;
    padding: 12px;
    margin: 0 16px 16px;
    box-shadow: var(--shadow-soft);
  }
  .content { display: flex; align-items: center; gap: 16px; }
  .cover {
    position: relative;
    flex: none;
    width: 112px; height: 63px;
    border-radius: 12px;
    display: flex; align-items: center; justify-content: center;
    overflow: hidden;
  }
  .text { flex: 1; min-width: 0; padding: 4px 0; display: flex; flex-direction: column; gap: 2px; }
  .meta { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
  .badge { font-size: 13px; font-weight: 700; letter-spacing: .5px; padding: 2px 8px; border-radius: 8px; color: var(--text-main); }
  .age { font-size: 13px; color: var(--text-muted); }
  .title { font-size: 16px; font-weight: 700; line-height: 22px; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .sub { font-size: 13px; color: var(--text-subtle); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

  /* B — site icon */
  .siteicon { width: 34px; height: 34px; border-radius: 9px; display: flex; align-items: center; justify-content: center; line-height: 1; box-shadow: 0 1px 3px rgba(0,0,0,.15); }
  .siteicon.round { border-radius: 50%; }

  /* C — illuminated initial */
  .lettrine {
    position: absolute;
    left: 10px; bottom: -13px;
    font-family: "New York", "Iowan Old Style", Georgia, "Times New Roman", serif;
    font-weight: 700;
    font-size: 84px;
    line-height: 1;
    opacity: .9;
  }

  /* D — content as picture */
  .wave { display: flex; align-items: center; gap: 2px; height: 34px; margin-top: -8px; }
  .wave i { display: block; width: 2px; border-radius: 1px; }
  .dur { position: absolute; right: 7px; bottom: 5px; font-size: 11px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .paper { background: #fff8d9; justify-content: flex-start; align-items: flex-start; padding: 7px 9px; }
  .paper p { margin: 0; font-family: "New York", "Iowan Old Style", Georgia, serif; font-style: italic; font-size: 9.5px; line-height: 12.5px; color: #4b4535; display: -webkit-box; -webkit-line-clamp: 4; -webkit-box-orient: vertical; overflow: hidden; }
  .page { background: #fff; border: 1px solid #ebe7e5; flex-direction: column; justify-content: flex-start; align-items: stretch; padding: 6px 8px; gap: 3px; }
  .pg-mast { font-family: "Times New Roman", serif; font-weight: 700; font-size: 9px; text-align: center; border-bottom: 1px solid #ddd; padding-bottom: 2px; }
  .pg-bar { display: flex; align-items: center; gap: 4px; }
  .pg-dot { width: 9px; height: 9px; border-radius: 50%; background: #ff4500; }
  .pg-sub { font-size: 7.5px; font-weight: 700; color: #555; }
  .pg-h { font-family: Georgia, serif; font-weight: 700; font-size: 8.5px; line-height: 10px; max-height: 20px; flex: none; color: #111; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
  .pg-l { height: 3px; border-radius: 2px; background: #e4e1de; }
</style>
</head>
<body>
<svg width="0" height="0" style="position:absolute">${SYMBOLS}</svg>
<div class="page-head">
  <h1>Vignette sans image — pistes</h1>
  <p>Le repli s'affiche quand un média n'a pas d'image, ou tant qu'elle n'est pas arrivée, ou si elle ne charge pas. Sur la base dev (345 médias) : <b>tous les audios</b> (18/18 — notes vocales, fichiers, vocaux WhatsApp), <b>tous les textes partagés</b> (4/4), <b>37 % des articles</b> (39/106 — lemonde.fr, reddit, LinkedIn, x.com, vimeo…), 7/28 podcasts, 8/120 vidéos, 2/61 documents.</p>
  <p>Même liste, même jeu de six lignes dans chaque colonne ; la ligne VIDÉO a une vraie image, pour juger le repli à côté.</p>
</div>
<div class="grid">
${COLUMNS.map(columnHtml).join("\n")}
</div>
</body>
</html>
`;

writeFileSync(join(HERE, "..", "code.html"), html);
console.log("code.html written");
