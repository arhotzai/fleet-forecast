/*
 * Fleet Forecast — product overview deck (investor level + workbook guide + hybrid use).
 * Output: assets/FLEET_FORECAST_OVERVIEW.pptx (served on Guide & Templates → "Presentation").
 *
 * Needs pptxgenjs, react, react-dom, react-icons, sharp on NODE_PATH, plus the pptx skill's
 * scripts/apply_theme.js (APPLY_THEME env var = its path).
 *   NODE_PATH=<node_modules> APPLY_THEME=<skill>/scripts/apply_theme.js node docs/guide/build_deck.js
 */
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const L = require("react-icons/lu");
const { applyTheme } = require(process.env.APPLY_THEME);

const OUT = path.join(__dirname, "..", "..", "assets", "FLEET_FORECAST_OVERVIEW.pptx");

const THEME = {
  name: "Fleet Forecast",
  headFontFace: "Calibri",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0B1730", lt1: "FFFFFF", dk2: "1E2B4A", lt2: "EEF3FA",
    accent1: "F2A93B", accent2: "2D7FF9", accent3: "18A38A", accent4: "D55181",
    accent5: "8C9BB5", accent6: "5AA9FF", hlink: "2D7FF9", folHlink: "1E2B4A",
  },
};
const K = THEME.colors;
const NAVY = K.dk1, INK = K.dk2, TINT = K.lt2, AMBER = K.accent1, BLUE = K.accent2, TEAL = K.accent3,
  PINK = K.accent4, SLATE = K.accent5, SKY = K.accent6, ICE = "CADCFC", MUTED = "5B6676";

async function icon(Comp, color, size = 256) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: String(size) }));
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.title = "Fleet Forecast — product overview";
  pres.author = "Fleet Forecast";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const W = 13.333;

  // ───────── layouts ─────────
  pres.defineSlideMaster({
    title: "TITLE_DARK", background: { color: NAVY },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 2.0, w: 11.7, h: 1.6, fontSize: 50, bold: true, color: "FFFFFF", valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.75, w: 11.0, h: 1.2, fontSize: 24, color: ICE, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "SECTION_DARK", background: { color: NAVY },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 3.0, w: 11.5, h: 1.1, fontSize: 40, bold: true, color: "FFFFFF", valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 4.25, w: 11.0, h: 0.9, fontSize: 20, color: ICE, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: "FFFFFF" },
    margin: [0.5, 0.6, 0.7, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.95, fontSize: 30, bold: true, color: NAVY, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { text: { text: "Fleet Forecast · Product overview", options: { x: 0.6, y: 6.95, w: 6, h: 0.3, fontSize: 10, color: SLATE, margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 6.95, w: 0.5, h: 0.3, fontSize: 10, color: SLATE, align: "right" },
  });

  // ───────── helpers ─────────
  const content = (section, title, notes) => {
    const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
    s.addText(title, { placeholder: "title" });
    if (notes) s.addNotes(notes);
    return s;
  };
  const card = (s, x, y, w, h, fill = TINT, name) =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12, objectName: name });
  const txt = (s, text, o) => s.addText(text, Object.assign({ isTextBox: true, margin: 0, color: INK, fontSize: 15, valign: "top" }, o));
  const badge = async (s, x, y, d, Comp, bg, fg = "FFFFFF") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg }, line: { color: bg } });
    const p = d * 0.22;
    s.addImage({ data: await icon(Comp, fg), x: x + p, y: y + p, w: d - 2 * p, h: d - 2 * p });
  };
  const num = (s, x, y, d, n, bg, fg = "FFFFFF") => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: bg }, line: { color: bg } });
    txt(s, String(n), { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: d * 26, bold: true, color: fg });
  };
  const arrow = (s, x, y, w) =>
    s.addShape(pres.shapes.RIGHT_ARROW, { x, y, w, h: 0.32, fill: { color: SLATE }, line: { color: SLATE } });
  const example = (s, lines, y = 4.95, h = 1.6) => {
    card(s, 0.6, y, 12.1, h, "FDF1DE");
    txt(s, "EXAMPLE FROM THE TEST DATABASE", { x: 0.9, y: y + 0.18, w: 8, h: 0.3, fontSize: 12, bold: true, color: "9A6510" });
    txt(s, lines.map(([b, t], k) => [{ text: b + "  ", options: { bold: true, color: NAVY } },
      { text: t, options: { breakLine: k < lines.length - 1 } }]).flat(),
    { x: 0.9, y: y + 0.55, w: 11.5, h: h - 0.7, fontSize: 15, paraSpaceAfter: 4 });
  };
  const sheetTable = (s, rows, y = 1.55) => {
    const head = ["Tab", "One row per", "Columns to fill", "Tip"].map((t) => ({
      text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY }, fontSize: 14 } }));
    const body = rows.map((r, i) => r.map((t, j) => ({
      text: t, options: { fontSize: 14, color: j === 0 ? NAVY : INK, bold: j === 0, fill: { color: i % 2 ? "FFFFFF" : TINT } } })));
    s.addTable([head, ...body], { x: 0.6, y, w: 12.1, colW: [2.1, 2.3, 4.4, 3.3], valign: "middle",
      border: { type: "solid", pt: 0.5, color: "D5DEEA" }, margin: [8, 9, 8, 9], autoPage: false });
  };

  // ═════════ 1. Title ═════════
  pres.addSection({ title: "Overview" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Overview" });
  s.addText("Fleet Forecast", { placeholder: "title" });
  s.addText("Maintenance and lease cash-flow intelligence for airlines", { placeholder: "body" });
  await badge(s, 0.8, 1.1, 0.9, L.LuPlane, AMBER, NAVY);
  txt(s, "Product overview · December 2026", { x: 0.8, y: 6.3, w: 8, h: 0.4, fontSize: 14, color: SLATE });
  s.addNotes("Fleet Forecast turns one airline workbook into a month-by-month maintenance plan and the lease cash flows that follow from it.");

  // ═════════ 2. Executive summary ═════════
  s = content("Overview", "One workbook in — every shop visit and every reserve dollar out",
    "Three ideas: the problem, the product, and where it stands today.");
  const exec = [
    [L.LuTriangleAlert, PINK, "The problem", "Airlines plan their largest maintenance costs — and the lease reserves that fund them — in fragile spreadsheets that break when the fleet changes."],
    [L.LuRoute, BLUE, "The product", "One relational workbook drives a technical projection of every unit, then rent, maintenance-reserve and end-of-lease cash flows, reconciled against lessor invoices."],
    [L.LuCircleCheck, TEAL, "Where it stands", "Projection, utilisation, market intelligence and exports are live. Cash flows, saved databases and invoice reconciliation are built and in final testing."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.7, 3.8, 4.6);
    await badge(s, x + 0.35, 2.05, 0.8, exec[i][0], exec[i][1]);
    txt(s, exec[i][2], { x: x + 0.35, y: 3.1, w: 3.1, h: 0.5, fontSize: 22, bold: true, color: NAVY });
    txt(s, exec[i][3], { x: x + 0.35, y: 3.75, w: 3.1, h: 2.4, fontSize: 17 });
  }

  // ═════════ 3. Problem ═════════
  pres.addSection({ title: "The opportunity" });
  s = content("The opportunity", "Maintenance planning still runs on spreadsheets that break",
    "Each of these is a real failure mode of the spreadsheet tool this product replaced.");
  const pains = [
    [L.LuFileSpreadsheet, "Logic hidden in column names", "Formulas parse meaning out of headers such as “ENG1-FH SLSV”. A new aircraft type means rebuilding the file."],
    [L.LuLink, "Bundling rules live in people’s heads", "Which checks are done together, and when an early visit is worth it, is rarely written down."],
    [L.LuWallet, "Finance works from a separate copy", "Reserve and end-of-lease cash flows are rebuilt by hand from the maintenance plan, months later."],
    [L.LuReceipt, "Lessor invoices checked line by line", "Rates, escalations and utilisation on every invoice are compared manually, if at all."],
  ];
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + (i % 2) * 6.15, y = 1.6 + Math.floor(i / 2) * 2.55;
    card(s, x, y, 5.95, 2.3);
    await badge(s, x + 0.3, y + 0.35, 0.75, pains[i][0], NAVY, AMBER);
    txt(s, pains[i][1], { x: x + 1.35, y: y + 0.35, w: 4.35, h: 0.5, fontSize: 18, bold: true, color: NAVY });
    txt(s, pains[i][2], { x: x + 1.35, y: y + 0.9, w: 4.35, h: 1.2, fontSize: 15 });
  }

  // ═════════ 4. Solution flow ═════════
  s = content("The opportunity", "From one workbook to decisions in four steps",
    "Everything downstream reads the same data, so maintenance and finance never disagree.");
  const flow = [
    [L.LuFileSpreadsheet, "Workbook", "Fleet, units, status, utilisation and contracts — one row per thing."],
    [L.LuWrench, "Technical projection", "Every unit projected month by month to its redelivery: each shop visit, with its reason."],
    [L.LuWallet, "Financial engine", "Rent, maintenance reserves and end-of-lease payments, historical and projected."],
    [L.LuScale, "Reconcile & decide", "Lessor invoices matched to the calculation; every difference flagged for approval."],
  ];
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + i * 3.15;
    card(s, x, 1.9, 2.75, 3.9);
    num(s, x + 0.3, 2.2, 0.6, i + 1, i === 3 ? AMBER : NAVY, i === 3 ? NAVY : "FFFFFF");
    await badge(s, x + 1.85, 2.2, 0.6, flow[i][0], "FFFFFF", NAVY);
    txt(s, flow[i][1], { x: x + 0.3, y: 3.1, w: 2.2, h: 0.75, fontSize: 19, bold: true, color: NAVY });
    txt(s, flow[i][2], { x: x + 0.3, y: 3.9, w: 2.2, h: 1.8, fontSize: 15 });
    if (i < 3) arrow(s, x + 2.8, 3.7, 0.3);
  }
  txt(s, "Excel stays the common language: anything stored can be downloaded as the same workbook, and uploaded back.",
    { x: 0.6, y: 6.1, w: 12.1, h: 0.5, fontSize: 15, italic: true, color: MUTED });

  // ═════════ 5. Differentiators ═════════
  s = content("The opportunity", "Four design choices set it apart",
    "These are architectural, not cosmetic — they are hard to retrofit into a spreadsheet or a generic MRO system.");
  const diff = [
    [L.LuLayers, BLUE, "Any aircraft type", "Schema-driven: maintenance rules are data, not code. ATR, Airbus, engines, APUs, gear and propellers use the same engine."],
    [L.LuPuzzle, TEAL, "Plug-in finance methods", "Each lease mechanism (flat, ratio curve, derate tables, true-ups) is one self-registering module. New contract terms slot in without rework."],
    [L.LuShieldCheck, AMBER, "Private by design", "Session-only by default; saving is an explicit choice. Each airline’s data is isolated at database level."],
    [L.LuSparkles, PINK, "AI where it pays", "Reads lessor invoices, answers plain-language questions, and briefs management on the lessor market."],
  ];
  for (let i = 0; i < 4; i++) {
    const x = 0.6 + (i % 2) * 6.15, y = 1.6 + Math.floor(i / 2) * 2.55;
    await badge(s, x, y + 0.1, 0.85, diff[i][0], diff[i][1]);
    txt(s, diff[i][2], { x: x + 1.15, y: y + 0.1, w: 4.8, h: 0.5, fontSize: 20, bold: true, color: NAVY });
    txt(s, diff[i][3], { x: x + 1.15, y: y + 0.7, w: 4.8, h: 1.5, fontSize: 15 });
  }

  // ═════════ 6. Users ═════════
  s = content("The opportunity", "Built for the three teams that share the maintenance bill",
    "One dataset, three views. The same projection answers each team's question.");
  const users = [
    [L.LuWrench, "Maintenance planning", ["When is each check, shop visit and LLP replacement due?", "Which events should be bundled?", "Will each unit meet its return condition?"]],
    [L.LuWallet, "Finance & treasury", ["What rent and reserves do we pay each month?", "What can we claim back at each shop visit?", "What do we owe at redelivery?"]],
    [L.LuHandshake, "Fleet & leasing", ["Which leases end when, and in what condition?", "Who are the lessors with capacity?", "Where are our fleet gaps?"]],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.7, 3.8, 4.6, i === 1 ? NAVY : TINT);
    await badge(s, x + 0.35, 1.95, 0.75, users[i][0], i === 1 ? AMBER : NAVY, i === 1 ? NAVY : "FFFFFF");
    txt(s, users[i][1], { x: x + 0.35, y: 2.95, w: 3.1, h: 0.5, fontSize: 20, bold: true, color: i === 1 ? "FFFFFF" : NAVY });
    txt(s, users[i][2].map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < 2, paraSpaceAfter: 8 } })),
      { x: x + 0.35, y: 3.6, w: 3.15, h: 2.5, fontSize: 16, color: i === 1 ? ICE : INK });
  }

  // ═════════ Section: How it works ═════════
  pres.addSection({ title: "How the app works" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "How the app works" });
  s.addText("How the app works", { placeholder: "title" });
  s.addText("Architecture, the two engines and a tour of the screens", { placeholder: "body" });
  num(s, 0.8, 1.9, 0.9, 1, AMBER, NAVY);

  // 8. Architecture
  s = content("How the app works", "A web app on a proven, low-cost stack",
    "Browser app, Python engine, Supabase for sign-in and the optional private database, Claude for AI features.");
  const arch = [
    [L.LuMonitor, "Web app", "React · hosted on Vercel", "Every screen, table export (CSV / Excel / PNG for slides) and data editor."],
    [L.LuServer, "Engine API", "Python · hosted on Render", "Reads the workbook, runs the projection and the financial engine, checks consistency."],
    [L.LuDatabase, "Supabase", "Sign-in · database · files", "Closed sign-up, the optional private database per user, stored contracts and invoices."],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.6, 3.6, 3.4);
    await badge(s, x + 0.3, 1.9, 0.75, arch[i][0], NAVY, AMBER);
    txt(s, arch[i][1], { x: x + 1.25, y: 1.95, w: 2.2, h: 0.4, fontSize: 20, bold: true, color: NAVY });
    txt(s, arch[i][2], { x: x + 1.25, y: 2.38, w: 2.2, h: 0.35, fontSize: 13, color: MUTED });
    txt(s, arch[i][3], { x: x + 0.3, y: 3.0, w: 3.0, h: 1.8, fontSize: 15 });
    if (i < 2) arrow(s, x + 3.65, 3.15, 0.4);
  }
  card(s, 0.6, 5.35, 12.1, 1.25, NAVY);
  await badge(s, 0.9, 5.55, 0.85, L.LuBrainCircuit, AMBER, NAVY);
  txt(s, [{ text: "Claude (Anthropic) ", options: { bold: true, color: "FFFFFF" } },
    { text: "reads invoices, answers questions in plain English and writes market briefings. It receives aggregated tables, never the raw upload.", options: { color: ICE } }],
  { x: 2.0, y: 5.55, w: 10.4, h: 0.85, fontSize: 15, valign: "middle" });

  // 9. Technical engine
  s = content("How the app works", "Rules × state × utilisation = a monthly shop-visit plan",
    "The engine walks every serialised unit forward one month at a time until its redelivery or the horizon.");
  const inputs = [["Rules", "Events: driver (FH, FC or calendar), limit, soft threshold, links"],
    ["State", "Unit_Status: life used since the last shop visit, TSN / CSN, LLP cycles"],
    ["Utilisation", "Annual FH / FC, growth and monthly seasonality per unit"]];
  for (let i = 0; i < 3; i++) {
    const y = 1.6 + i * 1.6;
    card(s, 0.6, y, 5.2, 1.35);
    txt(s, inputs[i][0], { x: 0.9, y: y + 0.2, w: 4.6, h: 0.4, fontSize: 18, bold: true, color: NAVY });
    txt(s, inputs[i][1], { x: 0.9, y: y + 0.65, w: 4.6, h: 0.6, fontSize: 14 });
  }
  arrow(s, 6.0, 3.65, 0.6);
  txt(s, "Every shop visit comes with its reason", { x: 6.85, y: 1.6, w: 5.8, h: 0.45, fontSize: 18, bold: true, color: NAVY });
  const reasons = [[BLUE, "Limit", "the unit’s own interval is reached"],
    [TEAL, "Hard link", "forced by another event on the same unit"],
    [AMBER, "Soft link", "brought forward because it is close to due"],
    [PINK, "LLP", "a life-limited part reaches its cycle limit"],
    [NAVY, "Redelivery condition", "done only to meet the lease return condition"]];
  reasons.forEach((r, i) => {
    const y = 2.25 + i * 0.85;
    s.addShape(pres.shapes.OVAL, { x: 6.85, y: y + 0.08, w: 0.32, h: 0.32, fill: { color: r[0] }, line: { color: r[0] } });
    txt(s, [{ text: r[1] + " — ", options: { bold: true, color: NAVY } }, { text: r[2] }],
      { x: 7.35, y, w: 5.35, h: 0.5, fontSize: 15, valign: "middle" });
  });

  // 10. Financial engine
  s = content("How the app works", "The same projection drives rent, reserves and end-of-lease payments",
    "Rate methods are plug-ins: each appears in the app's dropdowns automatically, with its own parameter form.");
  const methods = [["Flat rate", "One rate per FH, FC or month"],
    ["Ratio curve", "Rate by FH:FC ratio, interpolated"],
    ["Ratio × derate bands", "Pick the derate band, then interpolate on ratio"],
    ["Ratio × derate grid", "Interpolate on ratio and on derate"],
    ["Annual true-up", "Provisional rate reconciled to actual — credit or debit"]];
  txt(s, "Calculation methods", { x: 0.6, y: 1.55, w: 6, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  s.addTable([[{ text: "Method", options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } },
    { text: "How the rate is found", options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } }],
  ...methods.map((m, i) => m.map((t, j) => ({ text: t, options: { bold: j === 0, color: j === 0 ? NAVY : INK, fill: { color: i % 2 ? "FFFFFF" : TINT } } })))],
  { x: 0.6, y: 2.05, w: 6.6, colW: [2.5, 4.1], fontSize: 14, border: { type: "solid", pt: 0.5, color: "D5DEEA" }, margin: [5, 8, 5, 8] });
  txt(s, "Contract rules handled", { x: 7.7, y: 1.55, w: 5, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  const rules = ["Lease periods (extensions, amendments) with their own rent",
    "Escalation on a set date, then annual, semi-annual, quarterly or monthly",
    "Reserve balances carried across periods, claims up to balance or cap",
    "End-of-lease compensation: delivery vs return condition",
    "Boundary months split by calendar days"];
  txt(s, rules.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < rules.length - 1, paraSpaceAfter: 10 } })),
    { x: 7.7, y: 2.1, w: 5.0, h: 4.4, fontSize: 15 });

  // 11. App tour
  s = content("How the app works", "Five workspaces, one dataset",
    "Every table in the app exports to CSV, Excel or PNG.");
  const groups = [
    [L.LuGauge, BLUE, "Monitor", "Overview · Current fleet status · Fleet · Utilisation (actuals and assumptions) · Notifications"],
    [L.LuCalendarClock, TEAL, "Planning", "Shop-visit dashboard and calendar · Event log with reasons"],
    [L.LuPlane, AMBER, "Assets", "Aircraft detail · Engines & APUs · LLP status · Contracts · Cash flows · Documents"],
    [L.LuBrainCircuit, PINK, "Analyst", "Ask Claude in plain English · Market intelligence on lessors and orderbooks"],
    [L.LuDatabase, NAVY, "Data", "Edit data · Data editor · Export · Guide & templates"],
  ];
  for (let i = 0; i < 5; i++) {
    const col = i < 3 ? i : i - 3, row = i < 3 ? 0 : 1;
    const w = row === 0 ? 3.9 : 5.95;
    const x = 0.6 + col * (w + (row === 0 ? 0.2 : 0.2));
    const y = 1.6 + row * 2.6;
    card(s, x, y, w, 2.3);
    await badge(s, x + 0.3, y + 0.3, 0.7, groups[i][0], groups[i][1]);
    txt(s, groups[i][2], { x: x + 1.2, y: y + 0.4, w: w - 1.5, h: 0.5, fontSize: 20, bold: true, color: NAVY });
    txt(s, groups[i][3], { x: x + 0.3, y: y + 1.15, w: w - 0.6, h: 1.0, fontSize: 15 });
  }

  // ═════════ Section: Filling the workbook ═════════
  pres.addSection({ title: "Filling the workbook" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "Filling the workbook" });
  s.addText("Filling the workbook", { placeholder: "title" });
  s.addText("Sheet-by-sheet guidance — download the blank template or the filled test database from Guide & Templates", { placeholder: "body" });
  num(s, 0.8, 1.9, 0.9, 2, AMBER, NAVY);

  // 13. Workbook map
  s = content("Filling the workbook", "Fill the tabs in six steps — each step only references the ones before",
    "Define once, reference by ID: Tail, Component / Unit ID, Event_ID and Lease_ID must match exactly across tabs.");
  const steps = [
    ["Set-up", "Config · Unit_Types · Events · Event_Links", "The rules"],
    ["Fleet", "Fleet · Components", "What you operate"],
    ["Status", "Unit_Status · LLP_Registry · Event_History", "Life used today"],
    ["Utilisation", "Utilization · Historic_Utilization", "How hard it flies"],
    ["Contracts", "Leases · Lease_Periods · Lease_Events · Rate_History · Rate_Tables · Derate", "Who pays what"],
    ["Reserves", "MR_Opening_Balances · MR_Ledger · Invoice_Lines", "What was paid"],
  ];
  for (let i = 0; i < 6; i++) {
    const x = 0.6 + (i % 3) * 4.1, y = 1.6 + Math.floor(i / 3) * 2.35;
    card(s, x, y, 3.8, 2.15, i < 4 ? TINT : "FDF1DE");
    num(s, x + 0.3, y + 0.3, 0.6, i + 1, i < 4 ? NAVY : AMBER, i < 4 ? "FFFFFF" : NAVY);
    txt(s, steps[i][0], { x: x + 1.1, y: y + 0.28, w: 2.5, h: 0.4, fontSize: 20, bold: true, color: NAVY });
    txt(s, steps[i][2], { x: x + 1.1, y: y + 0.68, w: 2.5, h: 0.3, fontSize: 13, color: MUTED });
    txt(s, steps[i][1], { x: x + 0.3, y: y + 1.15, w: 3.2, h: 1.05, fontSize: 14 });
  }
  txt(s, "Steps 1–4 drive the maintenance projection. Steps 5–6 are optional: leave them empty and the finance pages simply stay idle.",
    { x: 0.6, y: 6.4, w: 12.1, h: 0.4, fontSize: 14, italic: true, color: MUTED });

  // 14-19 sheet tables
  s = content("Filling the workbook", "Step 1 · Set-up: the maintenance rules, defined once per type",
    "Rules are written per unit TYPE, so the sheets grow with the number of types, not the number of aircraft.");
  sheetTable(s, [
    ["Config", "setting", "As_Of_Date, Projection_End_Mode, Base_Currency", "The as-of date anchors every projection"],
    ["Unit_Types", "engine / APU type", "Unit_Kind, Unit_Type, LLP_Driver, LLP_Link_To_Event", "Set once and forget"],
    ["Events", "type × event", "Event_ID, Driver (FH / FC / months), Hard_Limit, Soft_Threshold_Years", "Event_ID never changes; the name is free text"],
    ["Event_Links", "link", "Source_Event, Target_Event, Link_Type (HARD / SOFT)", "An event can link to many others"],
  ]);
  example(s, [["Events", "PW1100 engine · FIV · driver FH · hard limit 12,350 FH · workscope HEAVY"],
    ["Event_Links", "A320ceo · 12Y → 6Y · HARD — doing the 12-year check always resets the 6-year check"]], 5.0, 1.5);

  s = content("Filling the workbook", "Step 2 · Fleet: every aircraft and every serialised unit",
    "Aircraft are rows. Engines, APUs, propellers and landing gear are components installed on a tail, or spares.");
  sheetTable(s, [
    ["Fleet", "aircraft, or spare engine / APU", "Tail, Aircraft_Family, MSN, Owner, Leased_Owned, Delivery_Date, Redelivery_Date, LHENG_ESN, RHENG_ESN, APU_SN, Asset_Kind", "The redelivery date ends each unit’s projection"],
    ["Components", "serialised unit", "Component_ID, Unit_Kind, Unit_Type, Installed_On_Tail, Position", "Spares: Position = SPARE and no tail"],
  ]);
  card(s, 0.6, 4.95, 12.1, 1.6);
  await badge(s, 0.9, 5.35, 0.8, L.LuLink, TEAL);
  txt(s, [{ text: "The serials link it all. ", options: { bold: true, color: NAVY } },
    { text: "The engine serial in Fleet (LHENG_ESN) is the Component_ID in Components and the Unit_ID in Unit_Status, Utilization and LLP_Registry. Type it the same everywhere." }],
  { x: 2.0, y: 5.15, w: 10.4, h: 1.2, fontSize: 15, valign: "middle" });

  s = content("Filling the workbook", "Step 3 · Status: how much life each unit has used",
    "Fill the since-last-shop-visit value in the column that matches the event's driver.");
  sheetTable(s, [
    ["Unit_Status", "unit × event", "Driver, SLSV_FH / SLSV_FC / SLSV_Months, TSN, CSN, Last_SV_Date, Redelivery_Min_Remaining", "Use the column that matches the driver"],
    ["LLP_Registry", "life-limited part", "Unit_ID, LLP_PN, LLP_SN, Limit_Cycles, Counter, ToGo", "Paste the latest LLP report"],
    ["Event_History", "past shop visit", "Unit_ID, Event_ID, Event_Date, TSN_At_Event, CSN_At_Event", "When present it becomes the source of truth"],
  ]);
  example(s, [["Unit_Status", "TS-OIL · 18K check · driver FH · 8,883.57 FH since the last visit · TSN 33,015 · CSN 18,218"],
    ["Event_History", "EN10154 · PRSV on 2016-09-12 at TSN 18,410 / CSN 13,560 — later counters are derived from it; disagreements are flagged"]], 5.0, 1.5);

  s = content("Filling the workbook", "Step 4 · Utilisation: forward assumptions and actual history",
    "Assumptions drive the projection; actuals feed the Utilisation page and historical cash flows.");
  sheetTable(s, [
    ["Utilization", "unit", "Annual_FH, Annual_FC, FH_FC_Ratio, Annual_Evolution_Pct, Min / Max_Annual_FH, Jan … Dec", "Monthly weights give the seasonality"],
    ["Historic_Utilization", "tail × month", "Tail, Month, Year, FHs, FCs", "0 = not in the fleet that month"],
  ]);
  card(s, 0.6, 4.6, 5.9, 1.95);
  txt(s, [{ text: "Projection", options: { bold: true, color: NAVY, breakLine: true } },
    { text: "Annual hours × growth × seasonality, capped by min / max. Example: engine V15114 flies 2,999.7 FH and 2,726 FC a year; July and August take 11 % each.", options: {} }], { x: 0.9, y: 4.8, w: 5.3, h: 1.6, fontSize: 15 });
  card(s, 6.8, 4.6, 5.9, 1.95);
  txt(s, [{ text: "Actuals", options: { bold: true, color: NAVY, breakLine: true } },
    { text: "Monthly FH / FC per tail since 2019, viewed by year, family, aircraft or any period. Example: TS-YZB flew 132.13 FH and 143.91 FC in January 2019.", options: {} }], { x: 7.1, y: 4.8, w: 5.3, h: 1.6, fontSize: 15 });

  s = content("Filling the workbook", "Step 5a · Contracts: who pays what, and from when",
    "Only leased assets need a Leases row. Each paying event gets one Lease_Events row per period.");
  sheetTable(s, [
    ["Leases", "leased asset", "Lease_ID, Asset_Kind, Asset_ID, Lessor, Delivery_Date, Redelivery_Date, Currency, Monthly_Rent", "Owned assets need no row"],
    ["Lease_Periods", "lease period", "Period_No, Period_Start, Period_End, Monthly_Rent, Rent_Escalation_Pct, Escalation_Frequency", "No gaps, no overlaps; empty = one period"],
    ["Lease_Events", "lease × paying event", "Event_ID, Unit_ID, Payment_Type (MR / EOL), Method, Basis, Rate or Rate_Table_ID, Escalation_Date", "The Method dropdown lists every method"],
  ]);
  example(s, [["Leases", "L-PIE-01 · aircraft TS-PIE · USD 270,000 a month, +2.5 % from 2025-10-01"],
    ["Lease_Periods", "Period 1 ends 2027-03-14; Period 2 (amendment) starts 2027-03-15 at USD 255,000"],
    ["Lease_Events", "MLG_RH · MR · FLAT · USD 18 per FC, +2.5 % a year, reimbursable"]], 5.0, 1.75);

  s = content("Filling the workbook", "Step 5b · Rates: what was actually charged, and the tables behind it",
    "Rate_History records reality: lessor rounding, true-ups and amendments.");
  sheetTable(s, [
    ["Rate_History", "rate change", "Lease_ID, Event_ID, Unit_ID, Effective_From, Rate, Reason, Source", "Record the rate the lessor actually invoiced"],
    ["Rate_Tables", "table cell", "Rate_Table_ID, Ratio, Derate (Derate_To), Rate", "Interpolated inside, clamped at the edges"],
    ["Derate", "engine × month", "Unit_ID, Year, Month, Derate_Pct, Assumed_Derate_Pct", "A row with no month = future assumption"],
  ]);
  example(s, [["Rate_History", "APU2029 · 39.20 per FH from 2026-01-01 — the lessor rounded (contract 39.14)"],
    ["Rate_Tables", "RT-V25-CURVE · ratio 1.2 → 125 · ratio 1.5 → 110, so ratio 1.35 → 117.50"],
    ["Derate", "EN10154 · January 2024 · 10.1 %"]], 4.7, 1.75);

  s = content("Filling the workbook", "Step 6 · Reserves and invoices: what has really been paid",
    "Usually filled by the app: invoices uploaded on Documents are read, matched and approved here.");
  sheetTable(s, [
    ["MR_Opening_Balances", "lease × event × unit", "As_Of_Date, Balance, Currency", "From the lessor’s latest reserve statement"],
    ["MR_Ledger", "reserve movement", "Date, Type (Accrual / Claim / Reimbursement / Payment), Amount", "Approved invoices post here"],
    ["Invoice_Lines", "invoice line", "Lease_ID, Event_ID, Unit_ID, Year, Month, Line_Type, Quantity, Rate, Amount", "Every difference ≥ 0.01 is flagged"],
    ["Settings · _Lists", "mapping / list", "Lessor-market mappings; dropdown lists", "Reference only — do not rename"],
  ]);
  example(s, [["MR_Opening_Balances", "L-CBP-01 · 24MT · USD 61,250 at 2026-06-30, from the lessor’s statement"],
    ["Invoice_Lines", "INV-SCP-2609 line 1 · rent September 2026 · USD 276,750 — matches the calculation"]], 5.0, 1.5);

  // Golden rules
  s = content("Filling the workbook", "Five rules that keep the workbook clean",
    "The app checks all of these on upload and on every edit, and lists what it finds.");
  const golden = [
    [L.LuLink, "Define once, reference by ID", "IDs are identical across tabs; names are free labels."],
    [L.LuCalendarClock, "Dates as YYYY-MM-DD", "One date format everywhere; blank means unknown."],
    [L.LuEye, "Blank is not zero", "A blank limit means “no limit”; 0 means zero."],
    [L.LuTriangleAlert, "Flags, never silent fixes", "Inconsistencies are reported for you to correct."],
    [L.LuFileText, "Read the Instructions tab", "Every tab is explained in the workbook itself."],
  ];
  for (let i = 0; i < 5; i++) {
    const y = 1.6 + i * 0.98;
    await badge(s, 0.6, y, 0.7, golden[i][0], i === 3 ? AMBER : NAVY, i === 3 ? NAVY : "FFFFFF");
    txt(s, golden[i][1], { x: 1.55, y: y + 0.03, w: 4.6, h: 0.65, fontSize: 18, bold: true, color: NAVY, valign: "middle" });
    txt(s, golden[i][2], { x: 6.2, y: y + 0.03, w: 6.5, h: 0.65, fontSize: 15, valign: "middle" });
  }

  // ═════════ Section: Hybrid use ═════════
  pres.addSection({ title: "Hybrid use" });
  s = pres.addSlide({ masterName: "SECTION_DARK", sectionTitle: "Hybrid use" });
  s.addText("Excel and your database", { placeholder: "title" });
  s.addText("Work session-only from a file, or save to a private database — and move between the two at any time", { placeholder: "body" });
  num(s, 0.8, 1.9, 0.9, 3, AMBER, NAVY);

  s = content("Hybrid use", "Two ways to work — you choose what is stored",
    "The default stores nothing. Saving is an explicit opt-in per user.");
  const modes = [
    [L.LuFileSpreadsheet, "Session only", "Default", ["Upload the workbook; the app runs on it", "Nothing is stored — cleared on close or sign-out", "Edit in memory and download the file back", "Best for one-off analysis and sensitive data"], TINT, NAVY],
    [L.LuDatabase, "My database", "Opt-in", ["“Save to my database” after an upload", "The app opens on your data every time", "Edit records in the app; history accumulates", "Contracts and invoices stored alongside"], NAVY, "FFFFFF"],
  ];
  for (let i = 0; i < 2; i++) {
    const x = 0.6 + i * 6.15, m = modes[i];
    card(s, x, 1.6, 5.95, 4.95, m[4]);
    await badge(s, x + 0.4, 1.95, 0.85, m[0], i ? AMBER : NAVY, i ? NAVY : "FFFFFF");
    txt(s, m[1], { x: x + 1.5, y: 1.95, w: 4, h: 0.5, fontSize: 24, bold: true, color: m[5] });
    txt(s, m[2], { x: x + 1.5, y: 2.45, w: 4, h: 0.35, fontSize: 14, color: i ? ICE : MUTED });
    txt(s, m[3].map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < 3, paraSpaceAfter: 10 } })),
      { x: x + 0.4, y: 3.2, w: 5.2, h: 3.1, fontSize: 16, color: i ? ICE : INK });
  }

  s = content("Hybrid use", "Updating your database straight from the app",
    "Every change runs the consistency checks and reruns the projection immediately.");
  const life = [
    [L.LuUpload, "Upload", "Excel file"],
    [L.LuEye, "Preview", "Added, changed and removed rows"],
    [L.LuDatabase, "Save", "To your private database"],
    [L.LuPencil, "Edit", "Data editor: add, edit, delete rows"],
    [L.LuReceipt, "Invoices", "Read, matched, approved"],
    [L.LuDownload, "Download", "Everything, as the same workbook"],
  ];
  for (let i = 0; i < 6; i++) {
    const x = 0.6 + i * 2.07;
    await badge(s, x + 0.45, 1.9, 0.95, life[i][0], i === 3 ? AMBER : NAVY, i === 3 ? NAVY : "FFFFFF");
    txt(s, life[i][1], { x, y: 3.0, w: 1.85, h: 0.45, fontSize: 18, bold: true, color: NAVY, align: "center" });
    txt(s, life[i][2], { x, y: 3.45, w: 1.85, h: 0.9, fontSize: 14, color: MUTED, align: "center" });
    if (i < 5) arrow(s, x + 1.6, 2.22, 0.35);
  }
  card(s, 0.6, 4.75, 12.1, 1.75);
  txt(s, [{ text: "Monthly routine: ", options: { bold: true, color: NAVY } },
    { text: "re-upload the workbook with new utilisation and status (the preview shows exactly what changes), or edit single records in the Data editor. Upload each lessor invoice on Documents and approve it — approved reserve amounts post to each component’s balance. ‘Erase everything’ (typed confirmation) removes all saved data." }],
  { x: 0.95, y: 4.95, w: 11.4, h: 1.4, fontSize: 15, valign: "middle" });

  s = content("Hybrid use", "Private by design",
    "Security is enforced by the database itself, not only by the app.");
  const sec = [
    [L.LuLock, "Isolated per workspace", "Row-level security: every row carries its workspace; a user can only ever read their own."],
    [L.LuShieldCheck, "No admin key in the app", "The engine connects with the signed-in user’s own token."],
    [L.LuUsers, "Closed sign-up", "Accounts are created by an administrator. Ready for airline teams with members."],
    [L.LuHistory, "Audit trail", "Every change is logged in an append-only log; the latest-update date is always shown."],
    [L.LuTrash2, "Erase on demand", "One action removes the database and stored documents."],
    [L.LuSparkles, "AI sees summaries", "Claude receives aggregated tables, never the uploaded files."],
  ];
  for (let i = 0; i < 6; i++) {
    const x = 0.6 + (i % 3) * 4.1, y = 1.6 + Math.floor(i / 3) * 2.55;
    card(s, x, y, 3.8, 2.3);
    await badge(s, x + 0.3, y + 0.3, 0.65, sec[i][0], NAVY, AMBER);
    txt(s, sec[i][1], { x: x + 1.1, y: y + 0.3, w: 2.5, h: 0.65, fontSize: 17, bold: true, color: NAVY, valign: "middle" });
    txt(s, sec[i][2], { x: x + 0.3, y: y + 1.1, w: 3.2, h: 1.1, fontSize: 14 });
  }

  // ═════════ Section: Roadmap ═════════
  pres.addSection({ title: "Roadmap" });
  s = content("Roadmap", "Where the product stands — and what comes next",
    "Status as of December 2026.");
  const road = [
    ["Live", TEAL, ["Maintenance projection for every unit", "Shop-visit dashboard, calendar, event log", "Utilisation actuals and assumptions", "Market intelligence on lessors", "Ask Claude · exports on every table"]],
    ["Built, final testing", AMBER, ["Contracts and lease cash flows", "Saved private database (hybrid)", "Data editor and change preview", "Invoice reading and reconciliation", "Notifications for escalations and gaps"]],
    ["Next", BLUE, ["Team workspaces for airlines", "Email reminders before key dates", "Shared, anonymised library of lease mechanisms", "Describe-a-mechanism builder in the app"]],
  ];
  for (let i = 0; i < 3; i++) {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.6, 3.8, 4.95);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: x + 0.3, y: 1.9, w: 2.6, h: 0.5, fill: { color: road[i][1] }, line: { color: road[i][1] }, rectRadius: 0.25 });
    txt(s, road[i][0], { x: x + 0.3, y: 1.9, w: 2.6, h: 0.5, fontSize: 16, bold: true, color: i === 1 ? NAVY : "FFFFFF", align: "center", valign: "middle" });
    txt(s, road[i][2].map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < road[i][2].length - 1, paraSpaceAfter: 12 } })),
      { x: x + 0.3, y: 2.75, w: 3.25, h: 3.6, fontSize: 16 });
  }

  // Closing
  s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Roadmap" });
  txt(s, "One workbook. Every shop visit. Every reserve dollar.", { x: 0.8, y: 2.4, w: 11.7, h: 1.6, fontSize: 44, bold: true, color: "FFFFFF", valign: "bottom" });
  txt(s, "Download the blank template, the filled test database and this deck from Guide & Templates in the app.", { x: 0.8, y: 4.25, w: 11.0, h: 1.0, fontSize: 22, color: ICE });
  await badge(s, 0.8, 1.1, 0.9, L.LuPlane, AMBER, NAVY);

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("written", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
