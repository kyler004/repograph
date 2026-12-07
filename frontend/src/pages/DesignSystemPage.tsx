import { useMemo, useState, type ComponentType } from 'react';
import {
  RiAddLine,
  RiAlertFill,
  RiAlertLine,
  RiApps2Line,
  RiArrowLeftLine,
  RiArrowRightSLine,
  RiBugLine,
  RiCheckLine,
  RiCheckboxCircleFill,
  RiCodeSSlashLine,
  RiCompass3Line,
  RiCpuLine,
  RiDeleteBinLine,
  RiErrorWarningFill,
  RiExpandDiagonalLine,
  RiFileCodeLine,
  RiFileCopyLine,
  RiFlowChart,
  RiFocus3Fill,
  RiFocus3Line,
  RiFontSize,
  RiGitBranchLine,
  RiGitCommitLine,
  RiGitRepositoryCommitsFill,
  RiGitRepositoryFill,
  RiGitRepositoryLine,
  RiLayoutGridLine,
  RiLinkM,
  RiLock2Fill,
  RiLockUnlockLine,
  RiLoopLeftLine,
  RiNodeTree,
  RiPaletteLine,
  RiPulseLine,
  RiRefreshLine,
  RiRestartLine,
  RiSearchLine,
  RiSettings3Line,
  RiShareLine,
  RiShieldCheckFill,
  RiSparkling2Fill,
  RiSparkling2Line,
  RiStackLine,
  RiTerminalBoxLine,
} from '@remixicon/react';
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardHeader,
  FieldLabel,
  FieldMessage,
  Input,
  Kbd,
  MetricTile,
  SearchInput,
  SegmentedControl,
  Select,
  StatusDot,
  Textarea,
  UnderlineTabs,
} from '../components/ui';
import {
  BLAST_HOP_TOKENS,
  COBALT_SCALE,
  CORE_PALETTE,
  GRAPH_REPO_COLORS,
  NAVY_SCALE,
  SEMANTIC_ACCENTS,
  SIGNAL_SCALE,
  SURFACE_LAYERS,
  type ScaleStep,
} from '../styles/designTokens';

type RemixIconComponent = ComponentType<{ className?: string }>;

interface IconEntry {
  name: string;
  style: 'line' | 'fill';
  domain: string;
  Icon: RemixIconComponent;
}

const REPOGRAPH_ICONS: IconEntry[] = [
  { name: 'RiGitRepositoryCommitsFill', style: 'fill', domain: 'Brand Mark', Icon: RiGitRepositoryCommitsFill },
  { name: 'RiGitRepositoryLine', style: 'line', domain: 'Repository List', Icon: RiGitRepositoryLine },
  { name: 'RiGitRepositoryFill', style: 'fill', domain: 'Active Repository', Icon: RiGitRepositoryFill },
  { name: 'RiGitBranchLine', style: 'line', domain: 'Hierarchical Layout', Icon: RiGitBranchLine },
  { name: 'RiNodeTree', style: 'line', domain: 'Architecture Graph', Icon: RiNodeTree },
  { name: 'RiFlowChart', style: 'line', domain: 'Dependency Flow', Icon: RiFlowChart },
  { name: 'RiFocus3Line', style: 'line', domain: 'Focus Symbol', Icon: RiFocus3Line },
  { name: 'RiFocus3Fill', style: 'fill', domain: 'Blast Radius Active', Icon: RiFocus3Fill },
  { name: 'RiLinkM', style: 'line', domain: 'Cross-Repo Bridge', Icon: RiLinkM },
  { name: 'RiShareLine', style: 'line', domain: 'Graph Edges', Icon: RiShareLine },
  { name: 'RiSearchLine', style: 'line', domain: 'Symbol Search', Icon: RiSearchLine },
  { name: 'RiAddLine', style: 'line', domain: 'Add Repository', Icon: RiAddLine },
  { name: 'RiRefreshLine', style: 'line', domain: 'Re-Index Trigger', Icon: RiRefreshLine },
  { name: 'RiRestartLine', style: 'line', domain: 'Reset Overview', Icon: RiRestartLine },
  { name: 'RiExpandDiagonalLine', style: 'line', domain: 'Fit Canvas', Icon: RiExpandDiagonalLine },
  { name: 'RiDeleteBinLine', style: 'line', domain: 'Delete Repository', Icon: RiDeleteBinLine },
  { name: 'RiCodeSSlashLine', style: 'line', domain: 'Symbol & Code Tab', Icon: RiCodeSSlashLine },
  { name: 'RiFileCodeLine', style: 'line', domain: 'Source File', Icon: RiFileCodeLine },
  { name: 'RiSparkling2Line', style: 'line', domain: 'AI Impact Tab', Icon: RiSparkling2Line },
  { name: 'RiSparkling2Fill', style: 'fill', domain: 'AI Brief Generated', Icon: RiSparkling2Fill },
  { name: 'RiAlertLine', style: 'line', domain: 'Orphan Route', Icon: RiAlertLine },
  { name: 'RiAlertFill', style: 'fill', domain: 'Warning Banner', Icon: RiAlertFill },
  { name: 'RiErrorWarningFill', style: 'fill', domain: 'Critical Risk', Icon: RiErrorWarningFill },
  { name: 'RiCheckboxCircleFill', style: 'fill', domain: 'Verified / Ready', Icon: RiCheckboxCircleFill },
  { name: 'RiLoopLeftLine', style: 'line', domain: 'Circular Cycle', Icon: RiLoopLeftLine },
  { name: 'RiGitCommitLine', style: 'line', domain: 'Dead Code Symbol', Icon: RiGitCommitLine },
  { name: 'RiFileCopyLine', style: 'line', domain: 'Copy Checklist', Icon: RiFileCopyLine },
  { name: 'RiTerminalBoxLine', style: 'line', domain: 'API Telemetry', Icon: RiTerminalBoxLine },
  { name: 'RiShieldCheckFill', style: 'fill', domain: 'Webhook Verified', Icon: RiShieldCheckFill },
  { name: 'RiPulseLine', style: 'line', domain: 'Health & Latency', Icon: RiPulseLine },
  { name: 'RiBugLine', style: 'line', domain: 'Diagnostics', Icon: RiBugLine },
  { name: 'RiCpuLine', style: 'line', domain: 'AST Worker', Icon: RiCpuLine },
];

const NAV_SECTIONS = [
  { id: 'palette', label: 'Color Palette', Icon: RiPaletteLine },
  { id: 'surfaces', label: 'Surfaces & Radii', Icon: RiStackLine },
  { id: 'typography', label: 'Typography', Icon: RiFontSize },
  { id: 'icons', label: 'Remix Icons', Icon: RiApps2Line },
  { id: 'components', label: 'UI Primitives', Icon: RiLayoutGridLine },
  { id: 'patterns', label: 'RepoGraph Patterns', Icon: RiCompass3Line },
];

const SAMPLE_CODE_LINES = [
  { no: 14, text: '@router.post("/invoices", response_model=InvoiceOut)', highlight: true },
  { no: 15, text: 'async def create_invoice(payload: InvoiceCreate):', highlight: true },
  { no: 16, text: '    tax = calculate_tax(payload.subtotal_cents, payload.region)', highlight: true },
  { no: 17, text: '    record = await create_invoice_record(payload, tax)', highlight: true },
  { no: 18, text: '    return InvoiceOut.from_orm(record)', highlight: true },
  { no: 19, text: '', highlight: false },
  { no: 20, text: '@router.get("/invoices/{invoice_id}")', highlight: false },
  { no: 21, text: 'async def get_invoice(invoice_id: str):', highlight: false },
];

function ScaleRamp({
  title,
  subtitle,
  steps,
  copiedKey,
  onCopy,
}: {
  title: string;
  subtitle: string;
  steps: ScaleStep[];
  copiedKey: string | null;
  onCopy: (key: string, value: string) => void;
}) {
  return (
    <div className="space-y-2.5">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-bold text-ink-primary">{title}</h3>
        <span className="text-xs text-ink-muted">{subtitle}</span>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-11 gap-1.5">
        {steps.map((s) => {
          const isCopied = copiedKey === s.token;
          return (
            <button
              key={s.token}
              type="button"
              onClick={() => onCopy(s.token, s.hex)}
              title={`Copy ${s.hex} (${s.token})`}
              className="group text-left rounded-[var(--radius-sm)] overflow-hidden border border-border-subtle hover:border-border-strong transition-all cursor-pointer bg-shell"
            >
              <div
                className="h-12 w-full relative flex items-start justify-between p-1.5"
                style={{ backgroundColor: s.hex }}
              >
                {s.anchor && (
                  <span
                    className={`px-1 py-0.5 rounded-[3px] text-[9px] font-bold uppercase tracking-wider ${
                      s.darkText
                        ? 'bg-navy-950/20 text-navy-950'
                        : 'bg-navy-50/20 text-navy-50'
                    }`}
                  >
                    Anchor
                  </span>
                )}
              </div>
              <div className="px-2 py-1.5 bg-shell">
                <div className="flex items-center justify-between gap-1">
                  <span className="text-[11px] font-bold text-ink-primary tabular-nums">
                    {s.step}
                  </span>
                  {isCopied && <RiCheckLine className="w-3 h-3 text-signal-400" />}
                </div>
                <div className="text-[10px] font-mono text-ink-muted uppercase">
                  {isCopied ? 'Copied' : s.hex}
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function DesignSystemPage() {
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [iconFilter, setIconFilter] = useState<'all' | 'line' | 'fill'>('all');
  const [iconQuery, setIconQuery] = useState('');
  const [direction, setDirection] = useState<'upstream' | 'both' | 'downstream'>('both');
  const [layoutMode, setLayoutMode] = useState<'hierarchical' | 'force'>('hierarchical');
  const [depth, setDepth] = useState<number>(3);
  const [inspectorTab, setInspectorTab] = useState<'code' | 'ai'>('code');
  const [activeRepoFilter, setActiveRepoFilter] = useState<string>('all');
  const [demoLoading, setDemoLoading] = useState(false);
  const [showBanner, setShowBanner] = useState(true);

  const handleCopy = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // Clipboard fallback in restricted contexts
    }
    setCopiedKey(key);
    window.setTimeout(() => {
      setCopiedKey((prev) => (prev === key ? null : prev));
    }, 1600);
  };

  const filteredIcons = useMemo(() => {
    const q = iconQuery.trim().toLowerCase();
    return REPOGRAPH_ICONS.filter((item) => {
      if (iconFilter !== 'all' && item.style !== iconFilter) return false;
      if (!q) return true;
      return (
        item.name.toLowerCase().includes(q) ||
        item.domain.toLowerCase().includes(q)
      );
    });
  }, [iconFilter, iconQuery]);

  const navigateHome = () => {
    window.history.pushState({}, '', '/');
    window.dispatchEvent(new PopStateEvent('popstate'));
  };

  const copyCssSnippet = () => {
    const css = `:root {
  --color-navy-950: #070D21; /* Abyss */
  --color-navy-800: #0F1B43; /* Midnight Navy */
  --color-signal-500: #389440; /* Signal Green */
  --color-cobalt-600: #121192; /* Royal Cobalt */
  --font-sans: 'Plus Jakarta Sans', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;
}`;
    handleCopy('css-tokens', css);
  };

  return (
    <div
      id="design-system-page"
      className="min-h-screen w-full bg-canvas text-ink-primary flex"
    >
      {/* Persistent Left Design System Navigation Rail */}
      <aside className="hidden lg:flex w-[248px] shrink-0 sticky top-0 h-screen flex-col border-r border-border-subtle bg-shell">
        <div className="px-5 py-5 border-b border-border-subtle">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-[var(--radius-md)] bg-cobalt-600 border border-cobalt-400/50 flex items-center justify-center text-navy-50 shadow-[var(--shadow-button)] relative">
              <RiGitRepositoryCommitsFill className="w-5 h-5" />
              <span className="w-2.5 h-2.5 rounded-full bg-signal-400 border-2 border-shell absolute -bottom-0.5 -right-0.5" />
            </div>
            <div>
              <div className="text-sm font-extrabold tracking-[-0.02em] text-ink-primary">
                RepoGraph
              </div>
              <div className="text-[11px] font-mono text-ink-muted">
                Design System v2.0
              </div>
            </div>
          </div>
        </div>

        <nav aria-label="Design System Sections" className="flex-1 p-3 space-y-1 overflow-y-auto">
          <div className="px-2.5 pt-1 pb-2 text-[10px] font-bold uppercase tracking-[0.09em] text-ink-muted">
            Foundations &amp; Patterns
          </div>
          {NAV_SECTIONS.map(({ id, label, Icon }) => (
            <a
              key={id}
              href={`#${id}`}
              className="flex items-center justify-between px-2.5 py-2 rounded-[var(--radius-sm)] text-[13px] font-medium text-ink-secondary hover:text-ink-primary hover:bg-surface transition-colors"
            >
              <span className="flex items-center gap-2.5">
                <Icon className="w-4 h-4 text-cobalt-300" />
                <span>{label}</span>
              </span>
              <RiArrowRightSLine className="w-3.5 h-3.5 text-navy-400" />
            </a>
          ))}
        </nav>

        <div className="p-4 border-t border-border-subtle space-y-2.5">
          <div className="grid grid-cols-4 gap-1.5">
            {CORE_PALETTE.map((swatch) => (
              <div
                key={swatch.id}
                title={`${swatch.name} (${swatch.hex})`}
                className="h-5 rounded-[4px] border border-navy-50/15"
                style={{ backgroundColor: swatch.hex }}
              />
            ))}
          </div>
          <Button
            variant="outline"
            size="sm"
            className="w-full"
            leadingIcon={<RiArrowLeftLine className="w-3.5 h-3.5" />}
            onClick={navigateHome}
          >
            Back to Explorer
          </Button>
        </div>
      </aside>

      {/* Main Scrollable Showcase */}
      <main className="flex-1 min-w-0">
        {/* Top Sticky Utility Bar */}
        <header className="sticky top-0 z-30 h-14 px-6 lg:px-10 border-b border-border-subtle bg-shell/95 backdrop-blur-md flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <span className="lg:hidden inline-flex items-center justify-center w-7 h-7 rounded-[var(--radius-sm)] bg-cobalt-600 text-navy-50">
              <RiGitRepositoryCommitsFill className="w-4 h-4" />
            </span>
            <div className="flex items-center gap-2 text-xs font-mono text-ink-muted truncate">
              <span className="text-ink-primary font-semibold">repograph</span>
              <span>/</span>
              <span className="text-signal-300">/design</span>
              <span className="hidden sm:inline text-navy-400">•</span>
              <span className="hidden sm:inline">Plus Jakarta Sans + Remix Icons</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              id="copy-css-tokens-btn"
              variant="secondary"
              size="sm"
              leadingIcon={
                copiedKey === 'css-tokens' ? (
                  <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
                ) : (
                  <RiFileCopyLine className="w-3.5 h-3.5" />
                )
              }
              onClick={copyCssSnippet}
            >
              {copiedKey === 'css-tokens' ? 'Tokens Copied' : 'Copy CSS Tokens'}
            </Button>
            <Button
              id="back-to-explorer-btn"
              variant="primary"
              size="sm"
              leadingIcon={<RiNodeTree className="w-3.5 h-3.5" />}
              onClick={navigateHome}
            >
              Open Explorer
            </Button>
          </div>
        </header>

        <div className="max-w-[1140px] mx-auto px-6 lg:px-10 py-10 space-y-14">
          {/* Page Hero */}
          <section className="space-y-4 border-b border-border-subtle pb-10">
            <div className="text-[11px] font-bold uppercase tracking-[0.1em] text-signal-400">
              RepoGraph Visual Language &amp; Component Specification
            </div>
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-6">
              <div className="space-y-3 max-w-2xl">
                <h1 className="text-3xl sm:text-4xl font-extrabold tracking-[-0.025em] leading-[1.12] text-ink-primary">
                  Design System
                </h1>
                <p className="text-sm sm:text-[15px] text-ink-secondary leading-relaxed">
                  Canonical dark-first architecture built strictly on{' '}
                  <span className="font-mono text-ink-primary">#0F1B43</span> Midnight Navy,{' '}
                  <span className="font-mono text-ink-primary">#070D21</span> Abyss,{' '}
                  <span className="font-mono text-signal-300">#389440</span> Signal Green, and{' '}
                  <span className="font-mono text-cobalt-200">#121192</span> Royal Cobalt — paired
                  with <strong className="text-ink-primary">Plus Jakarta Sans</strong> typography
                  and <strong className="text-ink-primary">Remix Icons</strong>.
                </p>
              </div>
              <div className="grid grid-cols-3 gap-2.5 shrink-0">
                <MetricTile label="Anchors" value="4" tone="cobalt" />
                <MetricTile label="Typeface" value="Jakarta" tone="default" />
                <MetricTile label="Icon Set" value="Remix" tone="signal" />
              </div>
            </div>
          </section>

          {/* SECTION 1: COLOR PALETTE */}
          <section id="palette" className="scroll-mt-20 space-y-8">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                01 / Color Foundations
              </div>
              <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                Locked Brand Palette &amp; Tonal Scales
              </h2>
              <p className="text-sm text-ink-muted">
                Click any swatch or tonal step to copy its exact hex value. All surfaces, interactive
                controls, and graph states derive directly from these four anchors.
              </p>
            </div>

            {/* 4 Hero Anchor Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {CORE_PALETTE.map((swatch) => {
                const isCopied = copiedKey === swatch.id;
                return (
                  <button
                    key={swatch.id}
                    type="button"
                    onClick={() => handleCopy(swatch.id, swatch.hex)}
                    className="group text-left rounded-[var(--radius-lg)] overflow-hidden border border-border-subtle hover:border-border-strong bg-shell transition-all cursor-pointer shadow-[var(--shadow-panel)] flex flex-col"
                  >
                    <div
                      className="h-44 p-4 flex flex-col justify-between relative"
                      style={{ backgroundColor: swatch.hex }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="px-2 py-0.5 rounded-[var(--radius-xs)] bg-navy-950/35 text-navy-50 text-[10px] font-mono font-semibold backdrop-blur-xs">
                          {swatch.contrastLabel}
                        </span>
                        <span className="w-7 h-7 rounded-[var(--radius-sm)] bg-navy-950/30 text-navy-50 flex items-center justify-center">
                          {swatch.locked ? (
                            <RiLock2Fill className="w-3.5 h-3.5" />
                          ) : (
                            <RiLockUnlockLine className="w-3.5 h-3.5" />
                          )}
                        </span>
                      </div>

                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-[0.08em] text-navy-50/75">
                          Hex
                        </div>
                        <div className="mt-0.5 flex items-center justify-between">
                          <span className="text-xl font-extrabold font-mono tracking-tight text-navy-50">
                            {swatch.hex}
                          </span>
                          <span className="text-[11px] font-semibold text-navy-50/90 inline-flex items-center gap-1">
                            {isCopied ? (
                              <>
                                <RiCheckLine className="w-3.5 h-3.5" />
                                Copied
                              </>
                            ) : (
                              <RiFileCopyLine className="w-3.5 h-3.5 opacity-60 group-hover:opacity-100 transition-opacity" />
                            )}
                          </span>
                        </div>
                      </div>
                    </div>

                    <div className="p-4 flex-1 flex flex-col justify-between gap-2.5 bg-surface">
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-bold text-ink-primary">{swatch.name}</span>
                          <span className="text-[10px] font-mono text-ink-muted">
                            {swatch.role}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs text-ink-secondary leading-relaxed">
                          {swatch.usage}
                        </p>
                      </div>
                      <div className="pt-2 border-t border-border-subtle flex items-center justify-between text-[10px] font-mono text-ink-muted">
                        <span>{swatch.token}</span>
                        <span>{swatch.rgb}</span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Derived Tonal Ramps */}
            <Card className="p-5 space-y-6">
              <ScaleRamp
                title="Midnight & Abyss Navy Scale"
                subtitle="Surfaces, chrome, borders, and crisp ink hierarchy"
                steps={NAVY_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
              <ScaleRamp
                title="Signal Green Scale"
                subtitle="Primary CTAs, ready status, active focus, positive validation"
                steps={SIGNAL_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
              <ScaleRamp
                title="Royal Cobalt Scale"
                subtitle="Brand mark, secondary CTAs, focus rings, interactive emphasis"
                steps={COBALT_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
            </Card>

            {/* Semantic Diagnostic Accents */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {SEMANTIC_ACCENTS.map((accent) => (
                <Card key={accent.token} className="p-4 space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <span
                        className="w-8 h-8 rounded-[var(--radius-sm)] border border-navy-50/15 shrink-0"
                        style={{ backgroundColor: accent.hex }}
                      />
                      <div>
                        <div className="text-sm font-bold text-ink-primary">{accent.name}</div>
                        <div className="text-[11px] text-ink-muted">{accent.role}</div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCopy(accent.token, accent.hex)}
                      className="px-2 py-1 rounded-[var(--radius-xs)] bg-canvas border border-border-subtle text-[11px] font-mono text-ink-secondary hover:text-ink-primary cursor-pointer"
                    >
                      {copiedKey === accent.token ? 'Copied' : accent.hex}
                    </button>
                  </div>
                  <p className="text-xs text-ink-secondary leading-relaxed">{accent.usage}</p>
                  <div className="grid grid-cols-3 gap-1.5 pt-1 text-[10px] font-mono">
                    <div
                      className="px-2 py-1 rounded-[var(--radius-xs)] text-center text-navy-50"
                      style={{ backgroundColor: accent.surfaceHex }}
                    >
                      Tint
                    </div>
                    <div
                      className="px-2 py-1 rounded-[var(--radius-xs)] text-center text-navy-950 font-semibold"
                      style={{ backgroundColor: accent.solidHex }}
                    >
                      Solid
                    </div>
                    <div
                      className="px-2 py-1 rounded-[var(--radius-xs)] text-center text-navy-950 font-semibold"
                      style={{ backgroundColor: accent.hex }}
                    >
                      Text/Edge
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          </section>

          {/* SECTION 2: SURFACES, ELEVATION & GEOMETRY */}
          <section id="surfaces" className="scroll-mt-20 space-y-6">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                02 / Surfaces &amp; Geometry
              </div>
              <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                Layered Navy Depth, Borders &amp; Radii
              </h2>
              <p className="text-sm text-ink-muted">
                Elevation is communicated through calibrated midnight-navy luminance steps, subtle
                top hairline highlights, and deep abyssal shadows — never neon outlines.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {SURFACE_LAYERS.map((layer) => (
                <div
                  key={layer.level}
                  className="rounded-[var(--radius-md)] p-4 flex flex-col justify-between gap-4 min-h-[168px]"
                  style={{
                    backgroundColor: layer.hex,
                    border: `1px solid ${layer.border}`,
                    boxShadow: 'inset 0 1px 0 rgba(244, 247, 255, 0.05)',
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase tracking-[0.08em] text-cobalt-200">
                      {layer.level}
                    </span>
                    <span className="text-[11px] font-mono text-ink-muted">{layer.hex}</span>
                  </div>
                  <div className="space-y-1">
                    <div className="text-sm font-bold text-ink-primary">{layer.name}</div>
                    <p className="text-xs text-ink-secondary leading-relaxed">
                      {layer.description}
                    </p>
                  </div>
                  <div className="text-[11px] font-mono text-signal-300">{layer.token}</div>
                </div>
              ))}
            </div>

            <Card className="p-5">
              <div className="flex flex-wrap items-center justify-between gap-6">
                <div className="space-y-1">
                  <h3 className="text-sm font-bold text-ink-primary">Radius &amp; Border Scale</h3>
                  <p className="text-xs text-ink-muted">
                    Tight technical radii keep dense architectural workspaces crisp and legible.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-4">
                  {[
                    { name: 'xs', px: '4px', cls: 'rounded-[4px]', use: 'Kbd, Inline Code' },
                    { name: 'sm', px: '6px', cls: 'rounded-[6px]', use: 'Buttons, Inputs' },
                    { name: 'md', px: '10px', cls: 'rounded-[10px]', use: 'Cards, Panels' },
                    { name: 'lg', px: '14px', cls: 'rounded-[14px]', use: 'Modals, Overlays' },
                  ].map((r) => (
                    <div key={r.name} className="flex items-center gap-3">
                      <div
                        className={`w-11 h-11 bg-surface-raised border border-border-strong flex items-center justify-center text-xs font-mono font-semibold text-ink-primary ${r.cls}`}
                      >
                        {r.px}
                      </div>
                      <div>
                        <div className="text-xs font-bold text-ink-primary">radius-{r.name}</div>
                        <div className="text-[11px] text-ink-muted">{r.use}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </Card>
          </section>

          {/* SECTION 3: TYPOGRAPHY */}
          <section id="typography" className="scroll-mt-20 space-y-6">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                03 / Typography
              </div>
              <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                Plus Jakarta Sans &amp; JetBrains Mono
              </h2>
              <p className="text-sm text-ink-muted">
                Self-hosted variable Plus Jakarta Sans drives UI hierarchy with tight negative
                heading tracking; JetBrains Mono with tabular numerals renders routes, line numbers,
                and graph telemetry.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <Card className="p-5 lg:col-span-2 divide-y divide-border-subtle">
                {[
                  {
                    role: 'Display',
                    spec: '32px / 1.15 • 800 • -0.025em',
                    sample: 'Cross-Repository Blast Radius',
                    cls: 'text-[32px] font-extrabold leading-[1.15] tracking-[-0.025em] text-ink-primary',
                  },
                  {
                    role: 'Heading 1',
                    spec: '24px / 1.20 • 700 • -0.020em',
                    sample: 'Architectural Diagnostics Overview',
                    cls: 'text-2xl font-bold leading-[1.2] tracking-[-0.02em] text-ink-primary',
                  },
                  {
                    role: 'Heading 2',
                    spec: '18px / 1.30 • 700 • -0.015em',
                    sample: 'Impacted Repositories & Contract Bridges',
                    cls: 'text-lg font-bold leading-[1.3] tracking-[-0.015em] text-ink-primary',
                  },
                  {
                    role: 'Heading 3',
                    spec: '15px / 1.35 • 600 • -0.010em',
                    sample: 'create_invoice • billing-api',
                    cls: 'text-[15px] font-semibold leading-[1.35] tracking-[-0.01em] text-ink-primary',
                  },
                  {
                    role: 'Body Copy',
                    spec: '14px / 1.55 • 400 • 0em',
                    sample:
                      'Traces N-hop upstream callers and downstream handlers across Python and TypeScript AST boundaries.',
                    cls: 'text-sm font-normal leading-[1.55] text-ink-secondary',
                  },
                  {
                    role: 'Eyebrow / Micro',
                    spec: '11px / 1.30 • 700 • +0.08em',
                    sample: 'ARCHITECTURAL DIAGNOSTICS',
                    cls: 'text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted',
                  },
                  {
                    role: 'Code & Telemetry',
                    spec: '12px / 1.55 • JetBrains Mono • tabular-nums',
                    sample: 'POST /api/v1/invoices  •  30 nodes  •  24 edges  •  18.4ms',
                    cls: 'text-xs font-mono tabular-nums text-signal-300',
                  },
                ].map((row) => (
                  <div key={row.role} className="py-4 first:pt-0 last:pb-0 space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="font-bold text-cobalt-200">{row.role}</span>
                      <span className="font-mono text-ink-muted">{row.spec}</span>
                    </div>
                    <div className={row.cls}>{row.sample}</div>
                  </div>
                ))}
              </Card>

              <div className="space-y-4">
                <Card className="p-5 space-y-4">
                  <div className="text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                    Font Weight Specimen
                  </div>
                  <div className="text-5xl font-extrabold tracking-[-0.03em] text-ink-primary">
                    Aa
                  </div>
                  <div className="text-xs font-semibold text-cobalt-200">
                    Plus Jakarta Sans Variable
                  </div>
                  <div className="space-y-2 pt-2 border-t border-border-subtle text-sm">
                    <div className="flex justify-between font-normal text-ink-secondary">
                      <span>Regular</span>
                      <span className="font-mono text-xs text-ink-muted">400</span>
                    </div>
                    <div className="flex justify-between font-medium text-ink-secondary">
                      <span>Medium</span>
                      <span className="font-mono text-xs text-ink-muted">500</span>
                    </div>
                    <div className="flex justify-between font-semibold text-ink-primary">
                      <span>SemiBold</span>
                      <span className="font-mono text-xs text-ink-muted">600</span>
                    </div>
                    <div className="flex justify-between font-bold text-ink-primary">
                      <span>Bold</span>
                      <span className="font-mono text-xs text-ink-muted">700</span>
                    </div>
                    <div className="flex justify-between font-extrabold text-ink-primary">
                      <span>ExtraBold</span>
                      <span className="font-mono text-xs text-ink-muted">800</span>
                    </div>
                  </div>
                </Card>

                <Card variant="canvas" className="p-5 space-y-3">
                  <div className="text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                    Tabular Numerals
                  </div>
                  <div className="font-mono tabular-nums space-y-1.5 text-sm">
                    <div className="flex justify-between">
                      <span className="text-ink-muted">Graph BFS</span>
                      <span className="text-signal-300 font-semibold">14.08 ms</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-ink-muted">Indexed Nodes</span>
                      <span className="text-ink-primary font-semibold">12,480</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-ink-muted">API Bridges</span>
                      <span className="text-bridge-300 font-semibold">05</span>
                    </div>
                  </div>
                </Card>
              </div>
            </div>
          </section>

          {/* SECTION 4: REMIX ICONS */}
          <section id="icons" className="scroll-mt-20 space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
              <div className="space-y-1">
                <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                  04 / Iconography
                </div>
                <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                  Remix Icons (@remixicon/react)
                </h2>
                <p className="text-sm text-ink-muted">
                  Exclusive icon system for RepoGraph. Line icons for 14–18px technical controls;
                  Fill icons for status signals, active states, and brand marks. Click to copy import.
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <SearchInput
                  value={iconQuery}
                  onChange={(e) => setIconQuery(e.target.value)}
                  onClear={() => setIconQuery('')}
                  placeholder="Filter icons..."
                  className="w-48"
                />
                <SegmentedControl
                  value={iconFilter}
                  onChange={setIconFilter}
                  tone="cobalt"
                  options={[
                    { value: 'all', label: 'All' },
                    { value: 'line', label: 'Line' },
                    { value: 'fill', label: 'Fill' },
                  ]}
                />
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3">
              {filteredIcons.map(({ name, style, domain, Icon }) => {
                const isCopied = copiedKey === name;
                return (
                  <button
                    key={name}
                    type="button"
                    onClick={() =>
                      handleCopy(name, `import { ${name} } from '@remixicon/react';`)
                    }
                    className="group p-3.5 rounded-[var(--radius-md)] bg-surface hover:bg-surface-raised border border-border-subtle hover:border-border-strong text-left transition-colors cursor-pointer flex items-start gap-3"
                  >
                    <div
                      className={`w-9 h-9 rounded-[var(--radius-sm)] shrink-0 flex items-center justify-center border ${
                        style === 'fill'
                          ? 'bg-cobalt-900/90 border-cobalt-400/40 text-cobalt-200'
                          : 'bg-canvas border-border-subtle text-ink-primary group-hover:text-signal-300'
                      }`}
                    >
                      <Icon className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-semibold text-ink-primary truncate">
                        {domain}
                      </div>
                      <div className="mt-0.5 text-[10px] font-mono text-ink-muted truncate">
                        {isCopied ? 'Import copied!' : name}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* SECTION 5: INTERACTIVE UI PRIMITIVES */}
          <section id="components" className="scroll-mt-20 space-y-6">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                05 / UI Primitives
              </div>
              <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                Buttons, Badges, Forms &amp; Controls
              </h2>
              <p className="text-sm text-ink-muted">
                Live interactive components implemented in{' '}
                <code className="text-cobalt-200">frontend/src/components/ui/</code> ready for the
                workspace refactor.
              </p>
            </div>

            {/* Buttons Card */}
            <Card>
              <CardHeader
                title="Buttons"
                subtitle="Signal Green for primary creation/confirmation, Royal Cobalt for brand & AI actions, Midnight Raised for secondary toolbar actions."
                icon={<RiSettings3Line className="w-4 h-4" />}
              />
              <div className="p-5 space-y-5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <Button
                    variant="primary"
                    leadingIcon={<RiAddLine className="w-4 h-4" />}
                  >
                    Add Repository
                  </Button>
                  <Button
                    variant="cobalt"
                    leadingIcon={<RiSparkling2Fill className="w-4 h-4" />}
                  >
                    Generate AI Brief
                  </Button>
                  <Button
                    variant="secondary"
                    leadingIcon={<RiRefreshLine className="w-4 h-4" />}
                  >
                    Re-Index
                  </Button>
                  <Button
                    variant="outline"
                    leadingIcon={<RiRestartLine className="w-4 h-4" />}
                  >
                    Reset Overview
                  </Button>
                  <Button variant="ghost">Cancel</Button>
                  <Button
                    variant="danger"
                    leadingIcon={<RiDeleteBinLine className="w-4 h-4" />}
                  >
                    Delete Repo
                  </Button>
                </div>

                <div className="pt-4 border-t border-border-subtle flex flex-wrap items-center gap-3">
                  <span className="text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted mr-2">
                    Sizes &amp; States
                  </span>
                  <Button size="xs" variant="primary">
                    XS Action
                  </Button>
                  <Button size="sm" variant="cobalt">
                    SM Action
                  </Button>
                  <Button size="md" variant="secondary">
                    MD Action
                  </Button>
                  <Button size="lg" variant="primary">
                    LG Action
                  </Button>
                  <Button
                    size="icon"
                    variant="secondary"
                    aria-label="Fit to screen"
                    title="Fit to screen"
                  >
                    <RiExpandDiagonalLine className="w-4 h-4" />
                  </Button>
                  <Button
                    size="sm"
                    variant="cobalt"
                    loading={demoLoading}
                    onClick={() => {
                      setDemoLoading(true);
                      window.setTimeout(() => setDemoLoading(false), 1200);
                    }}
                  >
                    {demoLoading ? 'Analyzing...' : 'Test Loading'}
                  </Button>
                  <Button size="sm" variant="primary" disabled>
                    Disabled
                  </Button>
                </div>
              </div>
            </Card>

            {/* Badges & Statuses */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Card>
                <CardHeader
                  title="Badges, Symbol Tags & Risk Pills"
                  subtitle="High-contrast status chips calibrated against #0F1B43."
                />
                <div className="p-5 space-y-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="signal" icon={<RiCheckboxCircleFill className="w-3 h-3" />}>
                      Ready
                    </Badge>
                    <Badge variant="cobalt-solid" icon={<RiSparkling2Fill className="w-3 h-3" />}>
                      Antigravity AI
                    </Badge>
                    <Badge variant="cobalt" mono>
                      billing-api
                    </Badge>
                    <Badge variant="amber" icon={<RiLinkM className="w-3 h-3" />}>
                      5 Cross-Repo
                    </Badge>
                    <Badge variant="crimson" icon={<RiErrorWarningFill className="w-3 h-3" />}>
                      Critical Risk
                    </Badge>
                    <Badge variant="azure" mono>
                      INHERITS
                    </Badge>
                    <Badge variant="navy" mono>
                      API
                    </Badge>
                    <Badge variant="navy" mono>
                      UI
                    </Badge>
                    <Badge variant="navy" mono>
                      FN
                    </Badge>
                    <Badge variant="outline" mono>
                      v2.0
                    </Badge>
                  </div>

                  <div className="pt-3 border-t border-border-subtle flex flex-wrap items-center gap-5">
                    <StatusDot state="ready" label="Indexed & Ready" />
                    <StatusDot state="indexing" label="Indexing AST" />
                    <StatusDot state="failed" label="Clone Failed" />
                    <StatusDot state="idle" label="Idle" />
                  </div>
                </div>
              </Card>

              <Card>
                <CardHeader
                  title="Segmented Controls, Tabs & Slider"
                  subtitle="Interactive graph direction, layout switcher, depth range, and inspector tabs."
                />
                <div className="p-5 space-y-4">
                  <div className="flex flex-wrap items-center gap-3">
                    <SegmentedControl
                      value={direction}
                      onChange={setDirection}
                      tone="signal"
                      options={[
                        { value: 'upstream', label: 'Upstream' },
                        { value: 'both', label: 'Both' },
                        { value: 'downstream', label: 'Downstream' },
                      ]}
                    />

                    <SegmentedControl
                      value={layoutMode}
                      onChange={setLayoutMode}
                      tone="cobalt"
                      options={[
                        {
                          value: 'hierarchical',
                          label: 'Hierarchical',
                          icon: <RiGitBranchLine className="w-3.5 h-3.5" />,
                        },
                        {
                          value: 'force',
                          label: 'Force',
                          icon: <RiShareLine className="w-3.5 h-3.5" />,
                        },
                      ]}
                    />
                  </div>

                  <div className="flex items-center gap-3 px-3.5 py-2 rounded-[var(--radius-sm)] bg-shell border border-border-subtle">
                    <span className="text-xs font-semibold text-ink-secondary">Hop Depth</span>
                    <input
                      type="range"
                      min={1}
                      max={6}
                      value={depth}
                      onChange={(e) => setDepth(Number(e.target.value))}
                      className="rg-slider flex-1"
                    />
                    <span className="w-6 text-center font-mono text-xs font-bold tabular-nums text-signal-300">
                      {depth}
                    </span>
                  </div>

                  <UnderlineTabs
                    activeId={inspectorTab}
                    onChange={setInspectorTab}
                    tabs={[
                      {
                        id: 'code',
                        label: 'Symbol & Code',
                        icon: <RiCodeSSlashLine className="w-3.5 h-3.5" />,
                      },
                      {
                        id: 'ai',
                        label: 'AI Impact Brief',
                        count: 3,
                        icon: <RiSparkling2Line className="w-3.5 h-3.5" />,
                      },
                    ]}
                  />
                </div>
              </Card>
            </div>

            {/* Form Controls & Alerts */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <Card>
                <CardHeader
                  title="Form Inputs & Validation"
                  subtitle="Recessed Abyss (#070D21) input wells with Cobalt focus rings and semantic validation."
                />
                <div className="p-5 space-y-4">
                  <div>
                    <FieldLabel htmlFor="ds-search">Global Symbol Search</FieldLabel>
                    <SearchInput
                      id="ds-search"
                      placeholder="Search functions, routes, components..."
                      shortcut="⌘K"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <FieldLabel htmlFor="ds-repo">Repository Name</FieldLabel>
                      <Input
                        id="ds-repo"
                        state="success"
                        defaultValue="billing-api"
                        leadingIcon={<RiGitRepositoryLine className="w-4 h-4 text-signal-400" />}
                      />
                      <FieldMessage tone="success">Valid slug format</FieldMessage>
                    </div>
                    <div>
                      <FieldLabel htmlFor="ds-branch">Default Branch</FieldLabel>
                      <Select id="ds-branch" defaultValue="main" className="w-full">
                        <option value="main">main</option>
                        <option value="develop">develop</option>
                        <option value="release">release</option>
                      </Select>
                    </div>
                  </div>

                  <div>
                    <FieldLabel htmlFor="ds-url">Git Clone URL</FieldLabel>
                    <Input
                      id="ds-url"
                      mono
                      state="error"
                      defaultValue="http://invalid-host/repo"
                    />
                    <FieldMessage tone="error">
                      Must use https://, git@, or file:/// scheme.
                    </FieldMessage>
                  </div>

                  <div>
                    <FieldLabel htmlFor="ds-change" optional>
                      Proposed Change Context
                    </FieldLabel>
                    <Textarea
                      id="ds-change"
                      rows={2}
                      placeholder="e.g. Add required currency field to InvoiceCreate payload..."
                    />
                  </div>
                </div>
              </Card>

              <Card>
                <CardHeader
                  title="Alert & System Banners"
                  subtitle="Structured status feedback for webhooks, indexing jobs, and API failures."
                  action={
                    !showBanner && (
                      <Button size="xs" variant="ghost" onClick={() => setShowBanner(true)}>
                        Restore
                      </Button>
                    )
                  }
                />
                <div className="p-5 space-y-3">
                  <AlertBanner
                    tone="info"
                    title="Cross-Repo Stitcher Active"
                    description="Matched 5 client HTTP calls from web-portal to FastAPI routes in billing-api."
                  />
                  <AlertBanner
                    tone="success"
                    title="Incremental Sync Complete"
                    description="Re-indexed 4 modified files in 142ms via GitHub push webhook."
                  />
                  <AlertBanner
                    tone="warning"
                    title="Circular Dependency Detected"
                    description="tax_calculator.py and discount_rules.py form a 2-file import cycle."
                  />
                  {showBanner && (
                    <AlertBanner
                      tone="danger"
                      title="Repository Clone Failed"
                      description="Authentication required for private remote. Add a read-only token and retry."
                      onDismiss={() => setShowBanner(false)}
                    />
                  )}
                </div>
              </Card>
            </div>
          </section>

          {/* SECTION 6: REPOGRAPH DOMAIN PATTERNS */}
          <section id="patterns" className="scroll-mt-20 space-y-6 pb-8">
            <div className="space-y-1">
              <div className="text-[11px] font-bold uppercase tracking-[0.09em] text-cobalt-300">
                06 / RepoGraph Domain Patterns
              </div>
              <h2 className="text-2xl font-bold tracking-[-0.02em] text-ink-primary">
                Refactored Workspace Blueprint
              </h2>
              <p className="text-sm text-ink-muted">
                Composite previews showing how the new palette, Plus Jakarta Sans, and Remix Icons
                come together across the Top Navigation, Sidebar, Graph Canvas, and Code/AI
                Inspector.
              </p>
            </div>

            {/* 6A. Top Nav Bar Preview */}
            <Card className="overflow-hidden">
              <div className="px-4 py-2 bg-canvas border-b border-border-subtle text-[11px] font-mono text-ink-muted flex items-center justify-between">
                <span>Pattern A — Top Navigation Shell</span>
                <span>h-14 • bg-shell (#0A122E)</span>
              </div>
              <div className="h-14 px-4 bg-shell flex items-center justify-between gap-4 overflow-x-auto">
                <div className="flex items-center gap-4 shrink-0">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-[var(--radius-sm)] bg-cobalt-600 border border-cobalt-400/50 flex items-center justify-center text-navy-50">
                      <RiGitRepositoryCommitsFill className="w-4 h-4" />
                    </div>
                    <div className="flex items-baseline gap-1.5">
                      <span className="text-sm font-extrabold tracking-[-0.02em] text-ink-primary">
                        RepoGraph
                      </span>
                      <span className="text-[10px] font-mono text-ink-muted">v2.0</span>
                    </div>
                  </div>

                  <button
                    type="button"
                    className="flex items-center justify-between gap-3 w-64 px-3 py-1.5 rounded-[var(--radius-sm)] bg-canvas border border-border-subtle hover:border-border-strong text-left transition-colors cursor-pointer"
                  >
                    <span className="flex items-center gap-2 text-xs text-ink-muted truncate">
                      <RiSearchLine className="w-3.5 h-3.5 text-cobalt-300 shrink-0" />
                      <span>Search symbols, routes, files...</span>
                    </span>
                    <Kbd>⌘K</Kbd>
                  </button>

                  <div className="flex items-center gap-1.5">
                    {[
                      { id: 'all', label: 'All Repos (2)', dot: null },
                      { id: 'billing', label: 'billing-api', dot: '#389440' },
                      { id: 'portal', label: 'web-portal', dot: '#484CE0' },
                    ].map((pill) => {
                      const active = activeRepoFilter === pill.id;
                      return (
                        <button
                          key={pill.id}
                          type="button"
                          onClick={() => setActiveRepoFilter(pill.id)}
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap border ${
                            active
                              ? 'bg-cobalt-600 text-navy-50 border-cobalt-400/50'
                              : 'text-ink-muted hover:text-ink-primary border-transparent hover:bg-surface'
                          }`}
                        >
                          {pill.dot && (
                            <span
                              className="w-2 h-2 rounded-full"
                              style={{ backgroundColor: pill.dot }}
                            />
                          )}
                          <span>{pill.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                <Button
                  size="sm"
                  variant="primary"
                  leadingIcon={<RiAddLine className="w-3.5 h-3.5" />}
                >
                  Add Repository
                </Button>
              </div>
            </Card>

            {/* 6B. Sidebar Repo Cards + Graph Canvas Visual Language */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              {/* Left Sidebar Card Preview */}
              <Card className="lg:col-span-4 overflow-hidden flex flex-col">
                <div className="px-4 py-2 bg-canvas border-b border-border-subtle text-[11px] font-mono text-ink-muted">
                  Pattern B — Sidebar &amp; Diagnostics
                </div>
                <div className="p-3.5 bg-shell flex-1 space-y-3">
                  <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                    <span>Repositories</span>
                    <span className="font-mono tabular-nums">2</span>
                  </div>

                  {[
                    {
                      name: 'billing-api',
                      color: '#389440',
                      nodes: 32,
                      edges: 18,
                      routes: 7,
                      status: 'ready' as const,
                    },
                    {
                      name: 'web-portal',
                      color: '#484CE0',
                      nodes: 15,
                      edges: 20,
                      routes: 0,
                      status: 'ready' as const,
                    },
                  ].map((repo) => (
                    <div
                      key={repo.name}
                      className="p-3 rounded-[var(--radius-md)] bg-surface border border-border-subtle space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span
                            className="w-2.5 h-2.5 rounded-[3px] shrink-0"
                            style={{ backgroundColor: repo.color }}
                          />
                          <span className="text-xs font-bold text-ink-primary truncate">
                            {repo.name}
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <StatusDot state={repo.status} />
                          <button
                            type="button"
                            aria-label={`Re-index ${repo.name}`}
                            className="p-1 rounded hover:bg-surface-raised text-ink-muted hover:text-ink-primary cursor-pointer"
                          >
                            <RiRefreshLine className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            aria-label={`Remove ${repo.name}`}
                            className="p-1 rounded hover:bg-crimson-900 text-ink-muted hover:text-crimson-300 cursor-pointer"
                          >
                            <RiDeleteBinLine className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                      <div className="flex items-center justify-between text-[11px] font-mono tabular-nums text-ink-muted">
                        <span>{repo.nodes} nodes</span>
                        <span>{repo.edges} edges</span>
                        <span>{repo.routes} routes</span>
                      </div>
                    </div>
                  ))}

                  <div className="pt-2 border-t border-border-subtle space-y-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                      Cross-Repo Bridge Item
                    </div>
                    <div className="p-3 rounded-[var(--radius-md)] bg-surface hover:bg-surface-raised border border-border-subtle hover:border-border-strong transition-colors cursor-pointer space-y-1.5">
                      <div className="flex items-center gap-1.5 text-[11px] font-mono font-semibold text-bridge-300">
                        <RiLinkM className="w-3.5 h-3.5 text-bridge-400 shrink-0" />
                        <span className="truncate">POST /api/v1/invoices</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-xs">
                        <span className="text-cobalt-200 font-semibold">web-portal</span>
                        <span className="text-ink-muted">→</span>
                        <span className="text-signal-300 font-semibold">billing-api</span>
                      </div>
                      <div className="text-[10px] font-mono text-ink-muted">
                        createInvoice → create_invoice
                      </div>
                    </div>
                  </div>
                </div>
              </Card>

              {/* Right Graph Visual Language Preview */}
              <Card className="lg:col-span-8 overflow-hidden flex flex-col">
                <div className="px-4 py-2 bg-canvas border-b border-border-subtle text-[11px] font-mono text-ink-muted flex items-center justify-between">
                  <span>Pattern C — Cytoscape Graph Visual Language</span>
                  <span>Canvas #070D21 • Cross-Repo Edge #F5B73B</span>
                </div>

                <div className="relative bg-canvas flex-1 p-5 flex flex-col justify-between gap-6 min-h-[340px]">
                  {/* Floating Telemetry Pill */}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="inline-flex items-center gap-3 px-3 py-1.5 rounded-[var(--radius-sm)] bg-surface/95 border border-border-subtle shadow-[var(--shadow-panel)] text-xs">
                      <span className="flex items-center gap-1.5 font-bold text-ink-primary">
                        <RiFocus3Fill className="w-3.5 h-3.5 text-bridge-400" />
                        Blast Radius
                      </span>
                      <span className="flex items-center gap-2.5 font-mono text-[11px] tabular-nums text-ink-muted">
                        <span>6 nodes</span>
                        <span>5 edges</span>
                        <span className="text-bridge-300 font-semibold">1 cross-repo</span>
                        <span className="text-signal-300">12.4ms</span>
                      </span>
                    </div>
                    <Badge variant="cobalt" mono>
                      Depth {depth} • {direction}
                    </Badge>
                  </div>

                  {/* Crisp Architectural Mini Graph SVG Specimen */}
                  <div className="w-full overflow-x-auto py-2">
                    <svg
                      viewBox="0 0 740 150"
                      className="w-full min-w-[540px] h-[145px]"
                      role="img"
                      aria-label="RepoGraph node and cross-repo edge visual specimen"
                    >
                      <defs>
                        <marker
                          id="arrow-navy"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="6"
                          markerHeight="6"
                          orient="auto-start-reverse"
                        >
                          <path d="M 0 1 L 10 5 L 0 9 z" fill="#4A65B5" />
                        </marker>
                        <marker
                          id="arrow-bridge"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="6"
                          markerHeight="6"
                          orient="auto-start-reverse"
                        >
                          <path d="M 0 1 L 10 5 L 0 9 z" fill="#F5B73B" />
                        </marker>
                      </defs>

                      {/* Edges */}
                      <line
                        x1="78"
                        y1="68"
                        x2="178"
                        y2="68"
                        stroke="#4A65B5"
                        strokeWidth="1.8"
                        markerEnd="url(#arrow-navy)"
                      />
                      <line
                        x1="220"
                        y1="68"
                        x2="384"
                        y2="68"
                        stroke="#F5B73B"
                        strokeWidth="2.4"
                        strokeDasharray="7 4"
                        markerEnd="url(#arrow-bridge)"
                      />
                      <line
                        x1="428"
                        y1="68"
                        x2="518"
                        y2="46"
                        stroke="#4A65B5"
                        strokeWidth="1.8"
                        markerEnd="url(#arrow-navy)"
                      />
                      <line
                        x1="428"
                        y1="68"
                        x2="518"
                        y2="96"
                        stroke="#4A65B5"
                        strokeWidth="1.8"
                        markerEnd="url(#arrow-navy)"
                      />

                      {/* Cross-repo route pill */}
                      <rect
                        x="236"
                        y="39"
                        width="134"
                        height="20"
                        rx="4"
                        fill="#0F1B43"
                        stroke="#D99316"
                        strokeWidth="1"
                      />
                      <text
                        x="303"
                        y="52"
                        textAnchor="middle"
                        fill="#F9CE6F"
                        fontSize="9"
                        fontFamily="JetBrains Mono Variable, monospace"
                        fontWeight="600"
                      >
                        POST /api/v1/invoices
                      </text>

                      {/* Node 1: UI Component (web-portal) */}
                      <rect
                        x="38"
                        y="48"
                        width="38"
                        height="38"
                        rx="9"
                        fill="#484CE0"
                        stroke="#FB923C"
                        strokeWidth="3"
                      />
                      <text
                        x="57"
                        y="104"
                        textAnchor="middle"
                        fill="#F4F7FF"
                        fontSize="11"
                        fontWeight="600"
                      >
                        InvoiceList
                      </text>
                      <text
                        x="57"
                        y="118"
                        textAnchor="middle"
                        fill="#7E94D4"
                        fontSize="9"
                        fontFamily="JetBrains Mono Variable, monospace"
                      >
                        Hop 2 • UI
                      </text>

                      {/* Node 2: Client Function (web-portal) */}
                      <circle
                        cx="200"
                        cy="68"
                        r="19"
                        fill="#484CE0"
                        stroke="#F05B6C"
                        strokeWidth="3"
                      />
                      <text
                        x="200"
                        y="104"
                        textAnchor="middle"
                        fill="#F4F7FF"
                        fontSize="11"
                        fontWeight="600"
                      >
                        createInvoice
                      </text>
                      <text
                        x="200"
                        y="118"
                        textAnchor="middle"
                        fill="#F7949F"
                        fontSize="9"
                        fontFamily="JetBrains Mono Variable, monospace"
                      >
                        Hop 1 • FN
                      </text>

                      {/* Node 3: Target API Endpoint Hexagon (billing-api) */}
                      <polygon
                        points="406,44 428,56 428,80 406,92 384,80 384,56"
                        fill="#389440"
                        stroke="#F5B73B"
                        strokeWidth="3.5"
                      />
                      <text
                        x="406"
                        y="110"
                        textAnchor="middle"
                        fill="#F4F7FF"
                        fontSize="11"
                        fontWeight="700"
                      >
                        create_invoice
                      </text>
                      <text
                        x="406"
                        y="124"
                        textAnchor="middle"
                        fill="#F9CE6F"
                        fontSize="9"
                        fontFamily="JetBrains Mono Variable, monospace"
                      >
                        Target • API
                      </text>

                      {/* Node 4: Service Function (billing-api) */}
                      <circle
                        cx="542"
                        cy="40"
                        r="17"
                        fill="#389440"
                        stroke="#F05B6C"
                        strokeWidth="2.8"
                      />
                      <text
                        x="570"
                        y="44"
                        textAnchor="start"
                        fill="#E0E7FA"
                        fontSize="11"
                        fontWeight="600"
                      >
                        calculate_tax
                      </text>

                      {/* Node 5: Persistence Function (billing-api) */}
                      <circle
                        cx="542"
                        cy="100"
                        r="17"
                        fill="#389440"
                        stroke="#56B4F9"
                        strokeWidth="2.8"
                      />
                      <text
                        x="570"
                        y="104"
                        textAnchor="start"
                        fill="#E0E7FA"
                        fontSize="11"
                        fontWeight="600"
                      >
                        create_invoice_record
                      </text>
                    </svg>
                  </div>

                  {/* Graph Legend & Repo Color Mapping */}
                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-navy-800 text-[11px] font-mono">
                    <div className="flex flex-wrap items-center gap-3 text-ink-muted">
                      {BLAST_HOP_TOKENS.map((h) => (
                        <span key={h.hop} className="inline-flex items-center gap-1.5">
                          <span
                            className="w-2.5 h-2.5 rounded-full"
                            style={{ backgroundColor: h.hex }}
                          />
                          <span>{h.hop}</span>
                        </span>
                      ))}
                    </div>
                    <div className="flex items-center gap-1.5">
                      {GRAPH_REPO_COLORS.slice(0, 4).map((rc) => (
                        <span
                          key={rc.name}
                          title={rc.name}
                          className="w-3.5 h-3.5 rounded-[3px] border border-navy-50/15"
                          style={{ backgroundColor: rc.hex }}
                        />
                      ))}
                    </div>
                  </div>
                </div>
              </Card>
            </div>

            {/* 6C. Code Inspector & AI Impact Brief Split Preview */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Code Inspector Preview */}
              <Card className="overflow-hidden flex flex-col">
                <div className="px-4 py-3 bg-surface border-b border-border-subtle flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <Badge variant="signal" mono>
                        API
                      </Badge>
                      <Badge variant="cobalt" mono>
                        billing-api
                      </Badge>
                    </div>
                    <div className="mt-1 text-sm font-bold text-ink-primary">
                      create_invoice
                    </div>
                    <div className="text-[11px] font-mono text-ink-muted">
                      app/routes/invoices.py:14-18
                    </div>
                  </div>
                  <Button
                    size="xs"
                    variant="primary"
                    leadingIcon={<RiFocus3Line className="w-3.5 h-3.5" />}
                  >
                    Blast Radius
                  </Button>
                </div>

                <div className="grid grid-cols-3 gap-2 p-3 bg-shell border-b border-border-subtle">
                  <MetricTile label="Callers" value={2} />
                  <MetricTile label="Callees" value={2} />
                  <MetricTile label="Cross-Repo" value={1} tone="amber" />
                </div>

                <div className="bg-canvas py-2.5 font-mono text-xs leading-[1.6] overflow-x-auto flex-1">
                  {SAMPLE_CODE_LINES.map((line) => (
                    <div
                      key={line.no}
                      className={`flex px-3 ${
                        line.highlight
                          ? 'bg-signal-500/14 border-l-2 border-signal-400'
                          : 'border-l-2 border-transparent'
                      }`}
                    >
                      <span className="w-8 shrink-0 select-none text-right pr-3 text-navy-400 tabular-nums">
                        {line.no}
                      </span>
                      <span
                        className={`whitespace-pre ${
                          line.highlight ? 'text-navy-50' : 'text-ink-muted'
                        }`}
                      >
                        {line.text || ' '}
                      </span>
                    </div>
                  ))}
                </div>
              </Card>

              {/* AI Impact Brief Preview */}
              <Card className="overflow-hidden flex flex-col">
                <div className="px-4 py-3 bg-surface border-b border-border-subtle flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <RiSparkling2Fill className="w-4 h-4 text-cobalt-300" />
                    <span className="text-sm font-bold text-ink-primary">
                      AI Impact Brief
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="crimson" icon={<RiErrorWarningFill className="w-3 h-3" />}>
                      High Risk
                    </Badge>
                    <Badge variant="cobalt-solid" mono>
                      Antigravity AI
                    </Badge>
                  </div>
                </div>

                <div className="p-4 bg-shell space-y-4 flex-1">
                  <p className="text-xs text-ink-secondary leading-relaxed">
                    Modifying <code className="text-ink-primary">POST /api/v1/invoices</code>{' '}
                    impacts <strong className="text-ink-primary">2 repositories</strong> across 1
                    cross-repo HTTP bridge (<code className="text-bridge-300">web-portal</code> →{' '}
                    <code className="text-signal-300">billing-api</code>).
                  </p>

                  <div className="space-y-2">
                    <div className="text-[10px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                      Impacted Repositories
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div className="px-3 py-2 rounded-[var(--radius-sm)] bg-surface border border-border-subtle flex items-center justify-between text-xs">
                        <span className="font-semibold text-ink-primary">billing-api</span>
                        <span className="font-mono text-[11px] tabular-nums text-signal-300">
                          4 sym • 3 files
                        </span>
                      </div>
                      <div className="px-3 py-2 rounded-[var(--radius-sm)] bg-surface border border-border-subtle flex items-center justify-between text-xs">
                        <span className="font-semibold text-ink-primary">web-portal</span>
                        <span className="font-mono text-[11px] tabular-nums text-cobalt-200">
                          2 sym • 2 files
                        </span>
                      </div>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold uppercase tracking-[0.08em] text-ink-muted">
                        PR Migration Checklist
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          handleCopy(
                            'checklist',
                            '- [ ] Update InvoiceCreate schema in billing-api\n- [ ] Update createInvoice payload in web-portal/src/api/client.ts'
                          )
                        }
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-signal-300 hover:text-signal-200 cursor-pointer"
                      >
                        {copiedKey === 'checklist' ? (
                          <>
                            <RiCheckLine className="w-3.5 h-3.5" />
                            Copied
                          </>
                        ) : (
                          <>
                            <RiFileCopyLine className="w-3.5 h-3.5" />
                            Copy MD
                          </>
                        )}
                      </button>
                    </div>
                    <pre className="p-3 rounded-[var(--radius-sm)] bg-canvas border border-border-subtle text-[11px] font-mono text-ink-secondary whitespace-pre-wrap leading-relaxed">
{`- [ ] Update InvoiceCreate schema in billing-api
- [ ] Align createInvoice() in web-portal/src/api/client.ts
- [ ] Verify calculate_tax() & create_invoice_record() tests`}
                    </pre>
                  </div>
                </div>
              </Card>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
