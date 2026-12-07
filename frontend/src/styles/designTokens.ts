export interface CoreSwatch {
  id: string;
  name: string;
  role: string;
  hex: string;
  rgb: string;
  token: string;
  contrastLabel: string;
  usage: string;
  textOnSwatch: string;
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
    role: 'Primary Surface',
    hex: '#0F1B43',
    rgb: 'rgb(15, 27, 67)',
    token: '--color-navy-800',
    contrastLabel: '16.5:1 AAA',
    usage: 'Cards, inspector drawers, sidebar panels, modals, floating graph toolbars.',
    textOnSwatch: '#F4F7FF',
    locked: true,
  },
  {
    id: 'abyss',
    name: 'Abyss',
    role: 'Canvas & Inset Well',
    hex: '#070D21',
    rgb: 'rgb(7, 13, 33)',
    token: '--color-navy-950',
    contrastLabel: '18.9:1 AAA',
    usage: 'Primary workspace canvas, Cytoscape graph viewport, code viewer well, form inputs.',
    textOnSwatch: '#F4F7FF',
    locked: true,
  },
  {
    id: 'signal-green',
    name: 'Signal Green',
    role: 'Primary Action & Ready',
    hex: '#389440',
    rgb: 'rgb(56, 148, 64)',
    token: '--color-signal-500',
    contrastLabel: '4.7:1 AA+',
    usage: 'Primary CTAs, active controls, ready repository state, verified focus & success.',
    textOnSwatch: '#F4F7FF',
    locked: false,
  },
  {
    id: 'royal-cobalt',
    name: 'Royal Cobalt',
    role: 'Brand & Secondary Accent',
    hex: '#121192',
    rgb: 'rgb(18, 17, 146)',
    token: '--color-cobalt-600',
    contrastLabel: '11.1:1 AAA',
    usage: 'Brand mark, secondary CTAs, active cobalt pills, AI Impact & interactive highlights.',
    textOnSwatch: '#F4F7FF',
    locked: false,
  },
];

export const NAVY_SCALE: ScaleStep[] = [
  { step: '950', hex: '#070D21', token: 'navy-950', anchor: true },
  { step: '900', hex: '#0A122E', token: 'navy-900' },
  { step: '800', hex: '#0F1B43', token: 'navy-800', anchor: true },
  { step: '700', hex: '#16265A', token: 'navy-700' },
  { step: '600', hex: '#203575', token: 'navy-600' },
  { step: '500', hex: '#2E4794', token: 'navy-500' },
  { step: '400', hex: '#4A65B5', token: 'navy-400' },
  { step: '300', hex: '#7E94D4', token: 'navy-300', darkText: true },
  { step: '200', hex: '#B8C5EA', token: 'navy-200', darkText: true },
  { step: '100', hex: '#E0E7FA', token: 'navy-100', darkText: true },
  { step: '50', hex: '#F4F7FF', token: 'navy-50', darkText: true },
];

export const SIGNAL_SCALE: ScaleStep[] = [
  { step: '950', hex: '#091E0D', token: 'signal-950' },
  { step: '900', hex: '#113617', token: 'signal-900' },
  { step: '800', hex: '#1B5223', token: 'signal-800' },
  { step: '700', hex: '#256E2E', token: 'signal-700' },
  { step: '600', hex: '#2E8136', token: 'signal-600' },
  { step: '500', hex: '#389440', token: 'signal-500', anchor: true },
  { step: '400', hex: '#4DB556', token: 'signal-400', darkText: true },
  { step: '300', hex: '#74CD7B', token: 'signal-300', darkText: true },
  { step: '200', hex: '#A6E2AB', token: 'signal-200', darkText: true },
  { step: '100', hex: '#D6F4D8', token: 'signal-100', darkText: true },
  { step: '50', hex: '#EFFBF0', token: 'signal-50', darkText: true },
];

export const COBALT_SCALE: ScaleStep[] = [
  { step: '950', hex: '#080745', token: 'cobalt-950' },
  { step: '900', hex: '#0C0B63', token: 'cobalt-900' },
  { step: '800', hex: '#0F0E7A', token: 'cobalt-800' },
  { step: '600', hex: '#121192', token: 'cobalt-600', anchor: true },
  { step: '500', hex: '#2325BD', token: 'cobalt-500' },
  { step: '400', hex: '#484CE0', token: 'cobalt-400' },
  { step: '300', hex: '#787DF2', token: 'cobalt-300', darkText: true },
  { step: '200', hex: '#A8ACFA', token: 'cobalt-200', darkText: true },
  { step: '100', hex: '#D4D7FD', token: 'cobalt-100', darkText: true },
  { step: '50', hex: '#EEF0FF', token: 'cobalt-50', darkText: true },
];

export const SEMANTIC_ACCENTS = [
  {
    name: 'Bridge Amber',
    role: 'Cross-Repo Contracts & Cycles',
    hex: '#F5B73B',
    solidHex: '#D99316',
    surfaceHex: '#2B2110',
    token: 'bridge-400',
    usage: 'CALLS_API dashed edges, circular imports, indexing status, Medium risk.',
  },
  {
    name: 'Alert Crimson',
    role: 'Critical Risk, Orphans & Hop 1',
    hex: '#F05B6C',
    solidHex: '#D9384D',
    surfaceHex: '#2D1120',
    token: 'crimson-400',
    usage: 'Direct 1-hop blast impact, orphaned routes, destructive confirmations, Critical risk.',
  },
  {
    name: 'Trace Azure',
    role: 'Indirect Hops & Inheritance',
    hex: '#56B4F9',
    solidHex: '#268FE0',
    surfaceHex: '#0D2545',
    token: 'azure-400',
    usage: 'Hop 3+ indirect blast nodes, class INHERITS edges, informational telemetry.',
  },
];

export const SURFACE_LAYERS = [
  {
    level: 'Level 0',
    name: 'Canvas / Well',
    token: 'bg-canvas',
    hex: '#070D21',
    border: '#162452',
    description: 'Deepest recessed layer for the Cytoscape canvas, code editor wells, and inset inputs.',
  },
  {
    level: 'Level 1',
    name: 'App Shell Chrome',
    token: 'bg-shell',
    hex: '#0A122E',
    border: '#1C2D63',
    description: 'Persistent frame housing the Top Navigation Bar, Sidebar container, and Inspector shell.',
  },
  {
    level: 'Level 2',
    name: 'Midnight Surface',
    token: 'bg-surface',
    hex: '#0F1B43',
    border: '#1C2D63',
    description: 'Primary card, modal, diagnostic item, and floating canvas control surface.',
  },
  {
    level: 'Level 3',
    name: 'Raised / Interactive',
    token: 'bg-surface-raised',
    hex: '#16265A',
    border: '#2B4188',
    description: 'Hover fills, active list selections, secondary buttons, and focused search rows.',
  },
];

export const GRAPH_REPO_COLORS = [
  { name: 'Primary Service (Signal)', hex: '#389440' },
  { name: 'Secondary Client (Cobalt)', hex: '#484CE0' },
  { name: 'Gateway / Shared (Azure)', hex: '#268FE0' },
  { name: 'Worker / Queue (Amber)', hex: '#D99316' },
  { name: 'Data Layer (Signal Bright)', hex: '#4DB556' },
  { name: 'External SDK (Cobalt Soft)', hex: '#787DF2' },
];

export const BLAST_HOP_TOKENS = [
  { hop: 'Target (0)', hex: '#F5B73B', label: 'Selected origin symbol' },
  { hop: 'Hop 1', hex: '#F05B6C', label: 'Direct caller / callee risk' },
  { hop: 'Hop 2', hex: '#FB923C', label: 'Transitive consumer' },
  { hop: 'Hop 3', hex: '#56B4F9', label: 'Extended downstream' },
  { hop: 'Hop 4–6', hex: '#787DF2', label: 'Peripheral blast boundary' },
];
