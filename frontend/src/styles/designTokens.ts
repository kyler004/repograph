export interface CoreSwatch {
  id: string;
  name: string;
  role: string;
  hex: string;
  rgb: string;
  token: string;
  contrastLabel: string;
  budget: string;
  usage: string;
  locked: boolean;
}

export interface ScaleStep {
  step: string;
  hex: string;
  token: string;
  anchor?: boolean;
  darkText?: boolean;
}

export const CORE_PALETTE: CoreSwatch[] = [
  {
    id: 'midnight',
    name: 'Midnight Navy',
    role: 'Elevated Surface',
    hex: '#0F1B43',
    rgb: '15, 27, 67',
    token: '--color-surface',
    contrastLabel: '16.5:1 AAA',
    budget: '~20% surface',
    usage: 'Elevated panels, modals, inspector headers, and active floating controls.',
    locked: true,
  },
  {
    id: 'abyss',
    name: 'Abyss',
    role: 'Canvas & Well',
    hex: '#070D21',
    rgb: '7, 13, 33',
    token: '--color-canvas',
    contrastLabel: '18.9:1 AAA',
    budget: '~70% canvas',
    usage: 'Primary workspace ground, Cytoscape viewport, code viewer well, and form fields.',
    locked: true,
  },
  {
    id: 'signal-green',
    name: 'Signal Green',
    role: 'Primary Action',
    hex: '#389440',
    rgb: '56, 148, 64',
    token: '--color-signal-500',
    contrastLabel: '4.7:1 AA+',
    budget: '<5% focal',
    usage: 'Reserved strictly for the single primary CTA per view, ready state, and target code lines.',
    locked: false,
  },
  {
    id: 'royal-cobalt',
    name: 'Royal Cobalt',
    role: 'Brand Accent',
    hex: '#121192',
    rgb: '18, 17, 146',
    token: '--color-cobalt-600',
    contrastLabel: '11.1:1 AAA',
    budget: '<5% accent',
    usage: 'Brand mark, AI secondary CTA, translucent active tints, and keyboard focus cues.',
    locked: false,
  },
];

export const NAVY_SCALE: ScaleStep[] = [
  { step: '950', hex: '#070D21', token: 'navy-950', anchor: true },
  { step: '900', hex: '#0A1129', token: 'navy-900' },
  { step: '850', hex: '#0C1534', token: 'navy-850' },
  { step: '800', hex: '#0F1B43', token: 'navy-800', anchor: true },
  { step: '700', hex: '#162454', token: 'navy-700' },
  { step: '600', hex: '#1E2F69', token: 'navy-600' },
  { step: '400', hex: '#4A5B8F', token: 'navy-400' },
  { step: '300', hex: '#6E7891', token: 'navy-300', darkText: true },
  { step: '200', hex: '#AEB6C8', token: 'navy-200', darkText: true },
  { step: '100', hex: '#DCE2EE', token: 'navy-100', darkText: true },
  { step: '50', hex: '#F5F7FA', token: 'navy-50', darkText: true },
];

export const SIGNAL_SCALE: ScaleStep[] = [
  { step: '950', hex: '#091B0D', token: 'signal-950' },
  { step: '900', hex: '#102F17', token: 'signal-900' },
  { step: '800', hex: '#1A4B24', token: 'signal-800' },
  { step: '700', hex: '#246831', token: 'signal-700' },
  { step: '600', hex: '#2E7F3B', token: 'signal-600' },
  { step: '500', hex: '#389440', token: 'signal-500', anchor: true },
  { step: '400', hex: '#4AB053', token: 'signal-400', darkText: true },
  { step: '300', hex: '#75CA7C', token: 'signal-300', darkText: true },
  { step: '200', hex: '#A8E1AD', token: 'signal-200', darkText: true },
  { step: '100', hex: '#D7F3DA', token: 'signal-100', darkText: true },
  { step: '50', hex: '#F0FBF1', token: 'signal-50', darkText: true },
];

export const COBALT_SCALE: ScaleStep[] = [
  { step: '950', hex: '#08083B', token: 'cobalt-950' },
  { step: '900', hex: '#0C0C58', token: 'cobalt-900' },
  { step: '800', hex: '#0F0F75', token: 'cobalt-800' },
  { step: '600', hex: '#121192', token: 'cobalt-600', anchor: true },
  { step: '500', hex: '#2325B8', token: 'cobalt-500' },
  { step: '400', hex: '#4C51DE', token: 'cobalt-400' },
  { step: '300', hex: '#7E83F0', token: 'cobalt-300', darkText: true },
  { step: '200', hex: '#B4B8FA', token: 'cobalt-200', darkText: true },
  { step: '100', hex: '#DCDFFD', token: 'cobalt-100', darkText: true },
  { step: '50', hex: '#F0F1FF', token: 'cobalt-50', darkText: true },
];

export const SEMANTIC_ACCENTS = [
  {
    name: 'Bridge Amber',
    role: 'Cross-Repo Contracts & Cycles',
    hex: '#EAB33F',
    token: 'bridge-400',
    usage: 'CALLS_API dashed edges, circular imports, indexing pulse, Medium risk.',
  },
  {
    name: 'Alert Crimson',
    role: 'Critical Risk, Orphans & Hop 1',
    hex: '#E96071',
    token: 'crimson-400',
    usage: 'Direct 1-hop blast impact, orphaned routes, destructive actions, Critical risk.',
  },
  {
    name: 'Trace Azure',
    role: 'Indirect Hops & Inheritance',
    hex: '#5BAFEF',
    token: 'azure-400',
    usage: 'Hop 3+ blast boundary, class INHERITS edges, informational telemetry.',
  },
];

export const SURFACE_LAYERS = [
  {
    level: '00',
    name: 'Abyss Canvas',
    token: 'bg-canvas',
    hex: '#070D21',
    usage: 'Default ground, graph viewport, code viewer well, recessed inputs.',
  },
  {
    level: '01',
    name: 'Chrome Shell',
    token: 'bg-shell',
    hex: '#090F26',
    usage: 'Top navigation bar, sidebar rail, inspector container.',
  },
  {
    level: '02',
    name: 'Subtle Panel',
    token: 'bg-surface-subtle',
    hex: '#0C1534',
    usage: 'Resting cards, diagnostic list items, grouped control strips.',
  },
  {
    level: '03',
    name: 'Midnight Surface',
    token: 'bg-surface',
    hex: '#0F1B43',
    usage: 'Elevated panels, modals, floating canvas overlays, popovers.',
  },
  {
    level: '04',
    name: 'Raised Interactive',
    token: 'bg-surface-raised',
    hex: '#152352',
    usage: 'Hovered list rows, pressed secondary buttons, active search rows.',
  },
];

export const INK_AND_BORDERS = [
  { name: 'Primary Ink', token: 'text-ink-primary', value: '#F5F7FA', note: 'Headings, active labels, symbol names' },
  { name: 'Secondary Ink', token: 'text-ink-secondary', value: '#AEB6C8', note: 'Body copy, descriptions, neutral metadata' },
  { name: 'Muted Ink', token: 'text-ink-muted', value: '#6E7891', note: 'Captions, file paths, inactive tabs' },
  { name: 'Hairline Border', token: 'border-border-hairline', value: 'rgba(232,238,252,0.07)', note: 'Section dividers, table rules, matrix grids' },
  { name: 'Subtle Border', token: 'border-border-subtle', value: 'rgba(232,238,252,0.11)', note: 'Resting inputs, elevated surfaces' },
  { name: 'Strong Border', token: 'border-border-strong', value: 'rgba(232,238,252,0.20)', note: 'Hovered controls, focused outlines' },
];

export const GRAPH_REPO_COLORS = [
  { name: 'Primary Service (Signal)', hex: '#389440' },
  { name: 'Secondary Client (Cobalt)', hex: '#4C51DE' },
  { name: 'Gateway / Shared (Azure)', hex: '#2B89D4' },
  { name: 'Worker / Queue (Amber)', hex: '#CE8C18' },
];

export const BLAST_HOP_TOKENS = [
  { hop: 'Target (0)', hex: '#EAB33F' },
  { hop: 'Hop 1', hex: '#E96071' },
  { hop: 'Hop 2', hex: '#F2994A' },
  { hop: 'Hop 3', hex: '#5BAFEF' },
  { hop: 'Hop 4–6', hex: '#7E83F0' },
];
