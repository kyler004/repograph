import type { NodeType, RiskLevel } from '../types/api';

const REPO_PALETTE = [
  '#0ea5e9', // Sky
  '#14b8a6', // Teal
  '#f59e0b', // Amber
  '#fb7185', // Coral
  '#34d399', // Emerald
  '#60a5fa', // Blue
];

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
      return '#fbbf24'; // Origin target (bright amber)
    case 1:
      return '#f43f5e'; // Direct risk (coral-red)
    case 2:
      return '#fb923c'; // 2nd hop (orange)
    case 3:
      return '#facc15'; // 3rd hop (yellow)
    case 4:
      return '#38bdf8'; // 4th hop (sky)
    default:
      return '#64748b'; // 5-6th hop (slate)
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
