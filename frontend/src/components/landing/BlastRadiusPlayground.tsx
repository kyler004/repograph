import { useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion, useScroll, useTransform } from 'motion/react';
import {
  RiAlertLine,
  RiArrowDownLine,
  RiArrowUpDownLine,
  RiArrowUpLine,
  RiCheckLine,
  RiCodeSSlashLine,
  RiFocus3Line,
  RiLinkM,
  RiSparkling2Fill,
  RiSparkling2Line,
} from '@remixicon/react';
import type { BlastDirection } from '../../types/api';
import { getHopColor, getNodeTypeLabel, getRiskBadgeVariant } from '../../utils/graphTheme';
import { Badge } from '../ui';
import {
  computeDemoBlastRadius,
  DEMO_EDGES,
  DEMO_NODE_HEIGHT,
  DEMO_NODE_MAP,
  DEMO_NODE_WIDTH,
  DEMO_NODES,
  DEMO_REPOS,
  type DemoCodeSpan,
  type DemoEdge,
} from './demoGraphData';

type PresetId = 'payment' | 'bridge' | 'orphan';
type InspectorTab = 'code' | 'ai';

const PRESETS: Array<{
  id: PresetId;
  label: string;
  nodeId: string;
  direction: BlastDirection;
  depth: number;
}> = [
  {
    id: 'payment',
    label: 'Payment Refactor',
    nodeId: 'process_payment',
    direction: 'both',
    depth: 3,
  },
  {
    id: 'bridge',
    label: 'API Contract Bridge',
    nodeId: 'route_pay',
    direction: 'both',
    depth: 2,
  },
  {
    id: 'orphan',
    label: 'Orphaned Route',
    nodeId: 'route_archive_orphan',
    direction: 'upstream',
    depth: 2,
  },
];

const DIRECTIONS: Array<{
  value: BlastDirection;
  label: string;
  icon: typeof RiArrowUpDownLine;
}> = [
  { value: 'upstream', label: 'Upstream', icon: RiArrowUpLine },
  { value: 'downstream', label: 'Downstream', icon: RiArrowDownLine },
  { value: 'both', label: 'Both', icon: RiArrowUpDownLine },
];

function spanToneClass(tone: DemoCodeSpan['tone']): string {
  switch (tone) {
    case 'keyword':
      return 'text-cobalt-300';
    case 'string':
      return 'text-signal-300';
    case 'route':
      return 'text-bridge-300';
    case 'type':
      return 'text-azure-300';
    case 'comment':
      return 'text-ink-muted italic';
    default:
      return 'text-ink-primary';
  }
}

function buildEdgePath(edge: DemoEdge): {
  d: string;
  labelX: number;
  labelY: number;
} {
  const source = DEMO_NODE_MAP[edge.sourceId];
  const target = DEMO_NODE_MAP[edge.targetId];
  const w = DEMO_NODE_WIDTH;
  const h = DEMO_NODE_HEIGHT;

  // Same column vertical call (e.g. InvoiceList -> InvoiceDetail, process_payment -> charge_card)
  if (Math.abs(source.x - target.x) < 10) {
    const x = source.x + w / 2;
    const y1 = source.y + h;
    const y2 = target.y;
    return {
      d: `M ${x} ${y1} L ${x} ${y2}`,
      labelX: x,
      labelY: (y1 + y2) / 2,
    };
  }

  // Vertical-stacked diagonal within same column group (e.g. useInvoices -> payInvoice)
  const x1 = source.x + w;
  const y1 = source.y + h / 2;
  const x2 = target.x;
  const y2 = target.y + h / 2;
  const dx = Math.max(36, (x2 - x1) * 0.45);

  return {
    d: `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`,
    labelX: (x1 + x2) / 2,
    labelY: (y1 + y2) / 2,
  };
}

export function BlastRadiusPlayground() {
  const containerRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ['start end', 'start center'],
  });
  const frameY = useTransform(scrollYProgress, [0, 1], [10, 0]);
  const frameScale = useTransform(scrollYProgress, [0, 1], [0.99, 1]);

  const [selectedNodeId, setSelectedNodeId] = useState<string>('process_payment');
  const [direction, setDirection] = useState<BlastDirection>('both');
  const [depth, setDepth] = useState<number>(3);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('code');

  const activePreset = PRESETS.find(
    (p) => p.nodeId === selectedNodeId && p.direction === direction && p.depth === depth
  )?.id;

  const blast = useMemo(
    () => computeDemoBlastRadius(selectedNodeId, direction, depth),
    [selectedNodeId, direction, depth]
  );

  const selectedNode = DEMO_NODE_MAP[selectedNodeId] ?? DEMO_NODES[0];

  const handleApplyPreset = (preset: (typeof PRESETS)[number]) => {
    setSelectedNodeId(preset.nodeId);
    setDirection(preset.direction);
    setDepth(preset.depth);
  };

  return (
    <motion.div
      ref={containerRef}
      style={{ y: frameY, scale: frameScale }}
      className="w-full rounded-[var(--radius-lg)] border border-border-subtle bg-shell shadow-[var(--shadow-modal)] overflow-hidden"
    >
      {/* Top Workspace Control Bar */}
      <div className="px-4 py-3 border-b border-border-hairline bg-shell flex flex-wrap items-center justify-between gap-3">
        {/* Scenario Presets */}
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted mr-1.5 hidden sm:inline">
            Live Fixture
          </span>
          <div className="inline-flex flex-wrap items-center p-0.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline">
            {PRESETS.map((preset) => {
              const active = activePreset === preset.id;
              return (
                <button
                  key={preset.id}
                  id={`playground-preset-${preset.id}`}
                  type="button"
                  onClick={() => handleApplyPreset(preset)}
                  className={`relative px-2.5 py-1 rounded-[5px] text-xs font-medium transition-colors cursor-pointer ${
                    active ? 'text-ink-primary' : 'text-ink-muted hover:text-ink-primary'
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="playground-preset"
                      transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-[5px] bg-surface border border-border-subtle shadow-[var(--shadow-button)]"
                    />
                  )}
                  <span className="relative z-10">{preset.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Direction + Hop Depth Controls */}
        <div className="flex flex-wrap items-center gap-3">
          <div
            role="group"
            aria-label="Blast-radius traversal direction"
            className="inline-flex items-center p-0.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline"
          >
            {DIRECTIONS.map((dir) => {
              const active = direction === dir.value;
              const Icon = dir.icon;
              return (
                <button
                  key={dir.value}
                  id={`playground-dir-${dir.value}`}
                  type="button"
                  onClick={() => setDirection(dir.value)}
                  className={`relative inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[5px] text-xs font-medium transition-colors cursor-pointer ${
                    active ? 'text-ink-primary' : 'text-ink-muted hover:text-ink-primary'
                  }`}
                >
                  {active && (
                    <motion.span
                      layoutId="playground-direction"
                      transition={{ type: 'spring', stiffness: 380, damping: 30 }}
                      className="absolute inset-0 rounded-[5px] bg-surface border border-border-subtle shadow-[var(--shadow-button)]"
                    />
                  )}
                  <Icon className="w-3.5 h-3.5 relative z-10" />
                  <span className="relative z-10">{dir.label}</span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-2.5 px-2.5 py-1 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline">
            <label
              htmlFor="playground-depth-slider"
              className="text-[11px] font-medium text-ink-muted whitespace-nowrap"
            >
              Depth
            </label>
            <input
              id="playground-depth-slider"
              type="range"
              min={1}
              max={3}
              step={1}
              value={depth}
              onChange={(e) => setDepth(Number(e.target.value))}
              className="rg-slider w-20"
            />
            <span className="font-mono text-[11px] tabular-nums text-ink-primary w-11 text-right">
              {depth} {depth === 1 ? 'hop' : 'hops'}
            </span>
          </div>
        </div>
      </div>

      {/* Main Canvas + Inspector Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12">
        {/* Left: Interactive SVG Dependency Graph */}
        <div className="lg:col-span-7 xl:col-span-8 bg-canvas rg-dot-grid flex flex-col justify-between">
          {/* Repository Headers */}
          <div className="px-4 py-2.5 border-b border-border-hairline flex items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2 min-w-0">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: DEMO_REPOS[0].color }}
              />
              <span className="font-mono font-medium text-ink-primary">
                {DEMO_REPOS[0].name}
              </span>
              <span className="text-[11px] text-ink-muted hidden sm:inline">
                {DEMO_REPOS[0].stack}
              </span>
            </div>

            <span className="hidden sm:inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.08em] text-bridge-300">
              <RiLinkM className="w-3 h-3 text-bridge-400" />
              <span>CALLS_API Stitch</span>
            </span>

            <div className="flex items-center gap-2 min-w-0">
              <span className="text-[11px] text-ink-muted hidden sm:inline">
                {DEMO_REPOS[1].stack}
              </span>
              <span className="font-mono font-medium text-ink-primary">
                {DEMO_REPOS[1].name}
              </span>
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: DEMO_REPOS[1].color }}
              />
            </div>
          </div>

          {/* Interactive SVG Canvas */}
          <div className="px-2 sm:px-4 py-3 overflow-x-auto">
            <svg
              viewBox="0 0 980 390"
              className="w-full h-auto min-w-[680px] sm:min-w-0 select-none"
              aria-label="Interactive multi-repository dependency graph"
            >
              <defs>
                <marker
                  id="rg-arrow-muted"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#4A5B8F" />
                </marker>
                <marker
                  id="rg-arrow-active"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#AEB6C8" />
                </marker>
                <marker
                  id="rg-arrow-bridge"
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="#EAB33F" />
                </marker>
              </defs>

              {/* Cross-Repo Center Boundary Line */}
              <line
                x1="490"
                y1="14"
                x2="490"
                y2="376"
                stroke="rgba(232, 238, 252, 0.08)"
                strokeWidth="1"
                strokeDasharray="4 6"
              />

              {/* Directed Edges */}
              {DEMO_EDGES.map((edge) => {
                const { d, labelX, labelY } = buildEdgePath(edge);
                const active = blast.activeEdgeIds.has(edge.id);

                if (edge.isCrossRepo) {
                  const pillWidth = edge.label ? Math.max(134, edge.label.length * 6.5 + 16) : 120;
                  return (
                    <g
                      key={edge.id}
                      style={{
                        opacity: active ? 1 : 0.28,
                        transition: 'opacity 200ms ease',
                      }}
                    >
                      <path
                        d={d}
                        fill="none"
                        stroke="#EAB33F"
                        strokeWidth={active ? 2 : 1.3}
                        strokeDasharray="6 6"
                        markerEnd="url(#rg-arrow-bridge)"
                        className={active ? 'rg-cross-repo-edge' : undefined}
                      />
                      {edge.label && (
                        <g transform={`translate(${labelX - pillWidth / 2}, ${labelY - 11})`}>
                          <rect
                            width={pillWidth}
                            height="22"
                            rx="5"
                            fill="#0F1B43"
                            stroke={active ? 'rgba(234, 179, 63, 0.45)' : 'rgba(232, 238, 252, 0.11)'}
                            strokeWidth="1"
                          />
                          <text
                            x={pillWidth / 2}
                            y="14.5"
                            textAnchor="middle"
                            fill="#F4CC74"
                            fontSize="9.5"
                            fontFamily="var(--font-mono)"
                            fontWeight="500"
                          >
                            {edge.label}
                          </text>
                        </g>
                      )}
                    </g>
                  );
                }

                return (
                  <path
                    key={edge.id}
                    d={d}
                    fill="none"
                    stroke={active ? '#AEB6C8' : '#2A3D7E'}
                    strokeWidth={active ? 1.8 : 1.2}
                    markerEnd={active ? 'url(#rg-arrow-active)' : 'url(#rg-arrow-muted)'}
                    style={{
                      opacity: active ? 0.92 : 0.35,
                      transition: 'opacity 200ms ease, stroke 200ms ease',
                    }}
                  />
                );
              })}

              {/* Interactive Symbol Nodes */}
              {DEMO_NODES.map((node) => {
                const hop = blast.hopByNode[node.id];
                const isSelected = node.id === selectedNodeId;
                const isImpacted = hop !== undefined;
                const hopColor = isImpacted ? getHopColor(hop) : '#1E2F69';
                const repoAccent = node.repoName === 'web-portal' ? '#4C51DE' : '#389440';
                const borderStroke = isSelected
                  ? '#EAB33F'
                  : isImpacted
                  ? hopColor
                  : node.isOrphan
                  ? 'rgba(233, 96, 113, 0.45)'
                  : '#1E2F69';
                const fillColor = isSelected ? '#152352' : isImpacted ? '#0F1B43' : '#0A1129';
                const nodeOpacity = isImpacted ? 1 : node.isOrphan ? 0.62 : 0.36;
                const typeTag = getNodeTypeLabel(node.nodeType);
                const statusTag = isImpacted
                  ? hop === 0
                    ? 'TARGET'
                    : `H${hop}`
                  : node.isOrphan
                  ? 'ORPHAN'
                  : null;

                return (
                  <g
                    key={node.id}
                    role="button"
                    tabIndex={0}
                    aria-label={`${node.name} in ${node.repoName}`}
                    aria-pressed={isSelected}
                    onClick={() => setSelectedNodeId(node.id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedNodeId(node.id);
                      }
                    }}
                    transform={`translate(${node.x}, ${node.y})`}
                    style={{
                      opacity: nodeOpacity,
                      cursor: 'pointer',
                      transition: 'opacity 200ms ease',
                    }}
                    className="focus:outline-none"
                  >
                    <rect
                      width={DEMO_NODE_WIDTH}
                      height={DEMO_NODE_HEIGHT}
                      rx="8"
                      fill={fillColor}
                      stroke={borderStroke}
                      strokeWidth={isSelected ? 2 : isImpacted ? 1.5 : 1}
                    />

                    {/* Subtle Left Repo Indicator Bar */}
                    <rect
                      x="1"
                      y="10"
                      width="3"
                      height={DEMO_NODE_HEIGHT - 20}
                      rx="1.5"
                      fill={isImpacted ? hopColor : repoAccent}
                    />

                    {/* Top Row: Type Tag + Hop / Orphan Badge */}
                    <text
                      x="14"
                      y="20"
                      fill="#6E7891"
                      fontSize="9.5"
                      fontFamily="var(--font-mono)"
                      fontWeight="600"
                    >
                      {typeTag} · {node.language.toUpperCase()}
                    </text>

                    {statusTag && (
                      <g transform={`translate(${DEMO_NODE_WIDTH - 56}, 8)`}>
                        <rect
                          width="46"
                          height="16"
                          rx="4"
                          fill={
                            statusTag === 'ORPHAN'
                              ? 'rgba(207, 59, 78, 0.16)'
                              : 'rgba(15, 27, 67, 0.9)'
                          }
                          stroke={statusTag === 'ORPHAN' ? '#E96071' : hopColor}
                          strokeOpacity="0.55"
                          strokeWidth="0.9"
                        />
                        <text
                          x="23"
                          y="11"
                          textAnchor="middle"
                          fill={statusTag === 'ORPHAN' ? '#F39AA5' : hopColor}
                          fontSize="8.5"
                          fontFamily="var(--font-mono)"
                          fontWeight="600"
                        >
                          {statusTag}
                        </text>
                      </g>
                    )}

                    {/* Symbol Name */}
                    <text
                      x="14"
                      y="41"
                      fill="#F5F7FA"
                      fontSize="11"
                      fontFamily="var(--font-mono)"
                      fontWeight="600"
                    >
                      {node.name}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Canvas Footer Legend */}
          <div className="px-4 py-2.5 border-t border-border-hairline flex flex-wrap items-center justify-between gap-3 text-[11px] text-ink-muted">
            <div className="flex flex-wrap items-center gap-3.5">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-bridge-400" />
                <span>Target</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-crimson-400" />
                <span>Hop 1</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full" style={{ backgroundColor: '#F2994A' }} />
                <span>Hop 2</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-azure-400" />
                <span>Hop 3</span>
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-4 border-t border-dashed border-bridge-400" />
                <span className="font-mono text-[10px] text-bridge-300">CALLS_API</span>
              </span>
            </div>

            <div className="font-mono text-[11px] tabular-nums text-ink-secondary">
              CTE {blast.queryMs}ms · {blast.totalImpacted}/10 nodes · Click any symbol
            </div>
          </div>
        </div>

        {/* Right: Synchronized Code & AI Brief Inspector */}
        <div className="lg:col-span-5 xl:col-span-4 bg-shell border-t lg:border-t-0 lg:border-l border-border-hairline flex flex-col">
          {/* Selected Symbol Header */}
          <div className="p-4 border-b border-border-hairline">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Badge variant={selectedNode.repoName === 'billing-api' ? 'signal' : 'cobalt'} mono>
                  {getNodeTypeLabel(selectedNode.nodeType)}
                </Badge>
                <span className="text-xs font-mono text-ink-secondary">
                  {selectedNode.repoName}
                </span>
              </div>
              {selectedNode.isOrphan && (
                <Badge variant="crimson" icon={<RiAlertLine className="w-3 h-3" />}>
                  Orphaned
                </Badge>
              )}
            </div>

            <div className="mt-2.5 flex items-center gap-1.5">
              <RiFocus3Line className="w-3.5 h-3.5 text-bridge-400 shrink-0" />
              <h3 className="text-sm font-semibold font-mono text-ink-primary truncate">
                {selectedNode.name}
              </h3>
            </div>
            <p className="mt-1 text-[11px] font-mono tabular-nums text-ink-muted truncate">
              {selectedNode.filePath}:{selectedNode.startLine}–{selectedNode.endLine}
            </p>
          </div>

          {/* Impact Telemetry Strip */}
          <div className="grid grid-cols-3 divide-x divide-border-hairline border-b border-border-hairline bg-surface-subtle/50">
            <div className="px-3.5 py-2.5">
              <div className="text-[10px] uppercase tracking-[0.06em] text-ink-muted">Impacted</div>
              <div className="mt-0.5 text-sm font-semibold font-mono tabular-nums text-ink-primary">
                {blast.totalImpacted} symbols
              </div>
            </div>
            <div className="px-3.5 py-2.5">
              <div className="text-[10px] uppercase tracking-[0.06em] text-ink-muted">Repos</div>
              <div className="mt-0.5 text-sm font-semibold font-mono tabular-nums text-ink-primary">
                {blast.impactedRepos.length}
              </div>
            </div>
            <div className="px-3.5 py-2.5">
              <div className="text-[10px] uppercase tracking-[0.06em] text-ink-muted">Bridges</div>
              <div className="mt-0.5 text-sm font-semibold font-mono tabular-nums text-bridge-300">
                {blast.crossRepoBridges}
              </div>
            </div>
          </div>

          {/* Inspector Tabs */}
          <div className="px-4 pt-2.5 flex items-center gap-5 border-b border-border-hairline" role="tablist">
            <button
              id="playground-tab-code"
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'code'}
              onClick={() => setInspectorTab('code')}
              className={`relative inline-flex items-center gap-1.5 pb-2.5 text-xs font-medium transition-colors cursor-pointer ${
                inspectorTab === 'code'
                  ? 'text-ink-primary'
                  : 'text-ink-muted hover:text-ink-secondary'
              }`}
            >
              <RiCodeSSlashLine className="w-3.5 h-3.5" />
              <span>Symbol &amp; Code</span>
              {inspectorTab === 'code' && (
                <motion.div
                  layoutId="playground-inspector-tab"
                  transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                  className="absolute bottom-0 left-0 right-0 h-[1.5px] bg-signal-400"
                />
              )}
            </button>

            <button
              id="playground-tab-ai"
              type="button"
              role="tab"
              aria-selected={inspectorTab === 'ai'}
              onClick={() => setInspectorTab('ai')}
              className={`relative inline-flex items-center gap-1.5 pb-2.5 text-xs font-medium transition-colors cursor-pointer ${
                inspectorTab === 'ai'
                  ? 'text-ink-primary'
                  : 'text-ink-muted hover:text-ink-secondary'
              }`}
            >
              <RiSparkling2Line className="w-3.5 h-3.5 text-cobalt-300" />
              <span>AI Impact Brief</span>
              {inspectorTab === 'ai' && (
                <motion.div
                  layoutId="playground-inspector-tab"
                  transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                  className="absolute bottom-0 left-0 right-0 h-[1.5px] bg-signal-400"
                />
              )}
            </button>
          </div>

          {/* Tab Panel Content */}
          <div className="p-4 flex-1 flex flex-col justify-between min-h-[248px]">
            <AnimatePresence mode="wait">
              {inspectorTab === 'code' ? (
                <motion.div
                  key={`code-${selectedNode.id}`}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="flex flex-col h-full justify-between gap-3"
                >
                  <div className="rounded-[var(--radius-sm)] bg-canvas border border-border-hairline overflow-x-auto py-2">
                    {selectedNode.codeLines.map((line) => (
                      <div
                        key={line.lineNumber}
                        className={`flex items-start px-3 py-0.5 font-mono text-[11px] leading-[1.6] ${
                          line.highlight
                            ? 'bg-signal-500/[0.09] border-l-2 border-signal-400'
                            : 'border-l-2 border-transparent'
                        }`}
                      >
                        <span className="w-7 shrink-0 text-right pr-3 select-none tabular-nums text-ink-subtle">
                          {line.lineNumber}
                        </span>
                        <span className="whitespace-pre">
                          {line.spans.map((span, idx) => (
                            <span key={idx} className={spanToneClass(span.tone)}>
                              {span.text}
                            </span>
                          ))}
                        </span>
                      </div>
                    ))}
                  </div>

                  {selectedNode.normalizedRoute ? (
                    <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline text-[11px]">
                      <span className="text-ink-muted">Normalized Contract</span>
                      <span className="font-mono text-bridge-300 truncate">
                        {selectedNode.normalizedRoute}
                      </span>
                    </div>
                  ) : (
                    <div className="text-[11px] text-ink-muted">
                      Qualified ID:{' '}
                      <span className="font-mono text-ink-secondary break-all">
                        {selectedNode.qualifiedName}
                      </span>
                    </div>
                  )}
                </motion.div>
              ) : (
                <motion.div
                  key={`ai-${selectedNode.id}`}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -6 }}
                  transition={{ duration: 0.16 }}
                  className="space-y-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge variant={getRiskBadgeVariant(selectedNode.impactBrief.riskLevel)}>
                      {selectedNode.impactBrief.riskLevel} Risk
                    </Badge>
                    <Badge
                      variant="cobalt"
                      mono
                      icon={<RiSparkling2Fill className="w-3 h-3 text-cobalt-300" />}
                    >
                      {selectedNode.impactBrief.sourceMode}
                    </Badge>
                  </div>

                  <p className="text-xs text-ink-secondary leading-relaxed">
                    {selectedNode.impactBrief.summary}
                  </p>

                  <div className="pt-2 border-t border-border-hairline space-y-2">
                    <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted">
                      PR Migration Checklist
                    </div>
                    <ul className="space-y-1.5">
                      {selectedNode.impactBrief.checklist.map((item, idx) => (
                        <li
                          key={idx}
                          className="flex items-start gap-2 text-[11.5px] text-ink-secondary leading-snug"
                        >
                          <RiCheckLine className="w-3.5 h-3.5 text-signal-400 shrink-0 mt-0.5" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
    </motion.div>
  );
}
