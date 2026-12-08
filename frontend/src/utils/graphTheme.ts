import type { BadgeVariant } from '../components/ui';
import type { NodeType, RiskLevel } from '../types/api';

const REPO_PALETTE = [
  '#389440', // Signal Green (primary service)
  '#4C51DE', // Royal Cobalt 400 (secondary client)
  '#2B89D4', // Trace Azure (gateway / shared)
  '#CE8C18', // Bridge Amber (worker / queue)
  '#4AB053', // Signal 400 (data layer)
  '#7E83F0', // Cobalt 300 (external SDK)
];

export const CYTOSCAPE_THEME = {
  canvasBg: '#070D21',
  labelColor: '#F5F7FA',
  labelBg: '#070D21',
  defaultBorder: '#1E2F69',
  selectedBorder: '#4AB053',
  selectedOverlay: '#389440',
  edgeDefault: '#4A5B8F',
  edgeDefaultArrow: '#6E7891',
  edgeImports: '#2A3D7E',
  edgeImportsArrow: '#4A5B8F',
  edgeInherits: '#5BAFEF',
  edgeCrossRepo: '#EAB33F',
  edgeCrossRepoText: '#F4CC74',
  edgeCrossRepoPillBg: '#0F1B43',
  fontSans: "'Plus Jakarta Sans Variable', 'Plus Jakarta Sans', sans-serif",
  fontMono: "'JetBrains Mono Variable', 'JetBrains Mono', monospace",
} as const;

export function getRepoColor(repoName: string, orderedRepos: string[]): string {
  const idx = orderedRepos.indexOf(repoName);
  if (idx >= 0) {
    return REPO_PALETTE[idx % REPO_PALETTE.length];
  }
  let hash = 0;
  for (let i = 0; i < repoName.length; i++) {
    hash = (hash * 31 + repoName.charCodeAt(i)) >>> 0;
  }
  return REPO_PALETTE[hash % REPO_PALETTE.length];
}

export function getHopColor(depth: number): string {
  switch (depth) {
    case 0:
      return '#EAB33F'; // Target origin
    case 1:
      return '#E96071'; // Hop 1 (direct risk)
    case 2:
      return '#F2994A'; // Hop 2 (transitive)
    case 3:
      return '#5BAFEF'; // Hop 3 (extended)
    default:
      return '#7E83F0'; // Hop 4-6 (boundary)
  }
}

export function getNodeTypeLabel(nodeType: NodeType): string {
  switch (nodeType) {
    case 'api_endpoint':
      return 'API';
    case 'component':
      return 'UI';
    case 'function':
      return 'FN';
    case 'class':
      return 'CLS';
    case 'file':
      return 'FILE';
  }
}

export function getRiskBadgeVariant(risk: RiskLevel): BadgeVariant {
  switch (risk) {
    case 'Critical':
    case 'High':
      return 'crimson';
    case 'Medium':
      return 'amber';
    case 'Low':
      return 'signal';
  }
}

export function getRiskBadgeClasses(risk: RiskLevel): string {
  switch (risk) {
    case 'Critical':
      return 'bg-rose-500/15 text-rose-300 border border-rose-500/40';
    case 'High':
      return 'bg-orange-500/15 text-orange-300 border border-orange-500/40';
    case 'Medium':
      return 'bg-amber-500/15 text-amber-300 border border-amber-500/40';
    case 'Low':
      return 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/40';
  }
}
