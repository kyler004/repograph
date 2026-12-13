import { useEffect, useMemo, useState, type ComponentType } from 'react';
import {
  RiAddLine,
  RiAlertLine,
  RiArrowLeftLine,
  RiBugLine,
  RiCheckLine,
  RiCheckboxCircleFill,
  RiCodeSSlashLine,
  RiCpuLine,
  RiDeleteBinLine,
  RiErrorWarningFill,
  RiExpandDiagonalLine,
  RiFileCodeLine,
  RiFileCopyLine,
  RiFlowChart,
  RiFocus3Fill,
  RiFocus3Line,
  RiGitBranchLine,
  RiGitCommitLine,
  RiGitRepositoryCommitsFill,
  RiGitRepositoryFill,
  RiGitRepositoryLine,
  RiLinkM,
  RiLock2Fill,
  RiLockUnlockLine,
  RiLoopLeftLine,
  RiNodeTree,
  RiPulseLine,
  RiRefreshLine,
  RiRestartLine,
  RiSearchLine,
  RiShareLine,
  RiShieldCheckFill,
  RiSparkling2Fill,
  RiSparkling2Line,
  RiTerminalBoxLine,
} from '@remixicon/react';
import {
  AlertBanner,
  Badge,
  Button,
  FieldLabel,
  FieldMessage,
  Input,
  Kbd,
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
  INK_AND_BORDERS,
  NAVY_SCALE,
  SEMANTIC_ACCENTS,
  SIGNAL_SCALE,
  SURFACE_LAYERS,
  type ScaleStep,
} from '../styles/designTokens';
import { navigate } from '../utils/navigation';

type RemixIconComponent = ComponentType<{ className?: string }>;

interface IconEntry {
  name: string;
  style: 'line' | 'fill';
  domain: string;
  Icon: RemixIconComponent;
}

const REPOGRAPH_ICONS: IconEntry[] = [
  { name: 'RiGitRepositoryCommitsFill', style: 'fill', domain: 'Brand Mark', Icon: RiGitRepositoryCommitsFill },
  { name: 'RiGitRepositoryLine', style: 'line', domain: 'Repository', Icon: RiGitRepositoryLine },
  { name: 'RiGitRepositoryFill', style: 'fill', domain: 'Active Repo', Icon: RiGitRepositoryFill },
  { name: 'RiGitBranchLine', style: 'line', domain: 'Hierarchical', Icon: RiGitBranchLine },
  { name: 'RiNodeTree', style: 'line', domain: 'Overview Graph', Icon: RiNodeTree },
  { name: 'RiFlowChart', style: 'line', domain: 'Call Chain', Icon: RiFlowChart },
  { name: 'RiFocus3Line', style: 'line', domain: 'Focus Symbol', Icon: RiFocus3Line },
  { name: 'RiFocus3Fill', style: 'fill', domain: 'Blast Active', Icon: RiFocus3Fill },
  { name: 'RiLinkM', style: 'line', domain: 'API Bridge', Icon: RiLinkM },
  { name: 'RiShareLine', style: 'line', domain: 'Force Layout', Icon: RiShareLine },
  { name: 'RiSearchLine', style: 'line', domain: 'Symbol Search', Icon: RiSearchLine },
  { name: 'RiAddLine', style: 'line', domain: 'Register Repo', Icon: RiAddLine },
  { name: 'RiRefreshLine', style: 'line', domain: 'Re-Index', Icon: RiRefreshLine },
  { name: 'RiRestartLine', style: 'line', domain: 'Reset View', Icon: RiRestartLine },
  { name: 'RiExpandDiagonalLine', style: 'line', domain: 'Fit Canvas', Icon: RiExpandDiagonalLine },
  { name: 'RiDeleteBinLine', style: 'line', domain: 'Remove Repo', Icon: RiDeleteBinLine },
  { name: 'RiCodeSSlashLine', style: 'line', domain: 'Code Inspector', Icon: RiCodeSSlashLine },
  { name: 'RiFileCodeLine', style: 'line', domain: 'Source File', Icon: RiFileCodeLine },
  { name: 'RiSparkling2Line', style: 'line', domain: 'AI Impact Tab', Icon: RiSparkling2Line },
  { name: 'RiSparkling2Fill', style: 'fill', domain: 'AI Generated', Icon: RiSparkling2Fill },
  { name: 'RiAlertLine', style: 'line', domain: 'Orphan Route', Icon: RiAlertLine },
  { name: 'RiErrorWarningFill', style: 'fill', domain: 'Critical Risk', Icon: RiErrorWarningFill },
  { name: 'RiCheckboxCircleFill', style: 'fill', domain: 'Verified', Icon: RiCheckboxCircleFill },
  { name: 'RiLoopLeftLine', style: 'line', domain: 'Import Cycle', Icon: RiLoopLeftLine },
  { name: 'RiGitCommitLine', style: 'line', domain: 'Dead Symbol', Icon: RiGitCommitLine },
  { name: 'RiFileCopyLine', style: 'line', domain: 'Copy Markdown', Icon: RiFileCopyLine },
  { name: 'RiTerminalBoxLine', style: 'line', domain: 'Telemetry', Icon: RiTerminalBoxLine },
  { name: 'RiShieldCheckFill', style: 'fill', domain: 'Webhook Valid', Icon: RiShieldCheckFill },
  { name: 'RiPulseLine', style: 'line', domain: 'Latency', Icon: RiPulseLine },
  { name: 'RiBugLine', style: 'line', domain: 'Diagnostics', Icon: RiBugLine },
  { name: 'RiCpuLine', style: 'line', domain: 'AST Parser', Icon: RiCpuLine },
  { name: 'RiLock2Fill', style: 'fill', domain: 'Locked Token', Icon: RiLock2Fill },
];

const NAV_SECTIONS = [
  { id: 'palette', label: 'Color Palette' },
  { id: 'surfaces', label: 'Surfaces & Ink' },
  { id: 'typography', label: 'Typography' },
  { id: 'icons', label: 'Remix Icons' },
  { id: 'components', label: 'UI Primitives' },
  { id: 'blueprint', label: 'Workspace Blueprint' },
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

function ContinuousScaleStrip({
  title,
  note,
  steps,
  copiedKey,
  onCopy,
}: {
  title: string;
  note: string;
  steps: ScaleStep[];
  copiedKey: string | null;
  onCopy: (key: string, value: string) => void;
}) {
  const [hovered, setHovered] = useState<ScaleStep | null>(null);

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex items-baseline gap-3">
          <h3 className="text-[13px] font-semibold text-ink-primary">{title}</h3>
          <span className="text-xs text-ink-muted">{note}</span>
        </div>
        <span className="font-mono text-[11px] tabular-nums text-ink-muted">
          {hovered ? `${hovered.token}  ${hovered.hex}` : 'Click any step to copy hex'}
        </span>
      </div>

      <div className="grid grid-cols-10 sm:grid-cols-11 rounded-[8px] overflow-hidden border border-border-hairline">
        {steps.map((s) => {
          const isCopied = copiedKey === s.token;
          return (
            <button
              key={s.token}
              type="button"
              onMouseEnter={() => setHovered(s)}
              onMouseLeave={() => setHovered(null)}
              onClick={() => onCopy(s.token, s.hex)}
              title={`${s.token} (${s.hex})`}
              className="group relative h-11 flex items-center justify-center transition-opacity hover:opacity-95 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-cobalt-400"
              style={{ backgroundColor: s.hex }}
            >
              {isCopied ? (
                <RiCheckLine
                  className={`w-3.5 h-3.5 ${s.darkText ? 'text-navy-950' : 'text-navy-50'}`}
                />
              ) : s.anchor ? (
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    s.darkText ? 'bg-navy-950/70' : 'bg-navy-50/85'
                  }`}
                />
              ) : null}
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-10 sm:grid-cols-11 gap-0.5 text-center">
        {steps.map((s) => (
          <div key={s.token} className="space-y-0.5">
            <div
              className={`font-mono text-[10px] tabular-nums ${
                s.anchor ? 'text-ink-primary font-semibold' : 'text-ink-muted'
              }`}
            >
              {s.step}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function DesignSystemPage() {
  const [activeSection, setActiveSection] = useState<string>('palette');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [iconFilter, setIconFilter] = useState<'all' | 'line' | 'fill'>('all');
  const [iconQuery, setIconQuery] = useState('');
  const [direction, setDirection] = useState<'upstream' | 'both' | 'downstream'>('both');
  const [layoutMode, setLayoutMode] = useState<'hierarchical' | 'force'>('hierarchical');
  const [depth, setDepth] = useState<number>(3);
  const [inspectorTab, setInspectorTab] = useState<'code' | 'ai'>('code');
  const [blueprintTab, setBlueprintTab] = useState<'code' | 'ai'>('code');
  const [activeRepoFilter, setActiveRepoFilter] = useState<string>('all');
  const [demoLoading, setDemoLoading] = useState(false);
  const [showBanner, setShowBanner] = useState(true);

  useEffect(() => {
    const ids = NAV_SECTIONS.map((s) => s.id);
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) {
          setActiveSection(visible[0].target.id);
        }
      },
      { rootMargin: '-15% 0px -65% 0px', threshold: 0 }
    );
    for (const id of ids) {
      const el = document.getElementById(id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, []);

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
    navigate('/app');
  };

  const copyCssSnippet = () => {
    const css = `:root {
  --color-canvas: #070D21;
  --color-surface: #0F1B43;
  --color-signal-500: #389440;
  --color-cobalt-600: #121192;
  --color-ink-primary: #F5F7FA;
  --color-ink-secondary: #AEB6C8;
  --color-ink-muted: #6E7891;
  --color-border-hairline: rgba(232, 238, 252, 0.07);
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
      {/* Quiet Left Navigation Rail */}
      <aside className="hidden lg:flex w-[224px] shrink-0 sticky top-0 h-screen flex-col border-r border-border-hairline bg-canvas">
        <div className="px-6 pt-7 pb-6">
          <button
            type="button"
            onClick={() => navigate('/')}
            title="Back to RepoGraph home"
            className="flex items-center gap-2.5 text-left rounded-[7px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-400/70 cursor-pointer hover:opacity-90 transition-opacity"
          >
            <div className="w-7 h-7 rounded-[7px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50 relative">
              <RiGitRepositoryCommitsFill className="w-4 h-4" />
              <span className="w-2 h-2 rounded-full bg-signal-400 ring-2 ring-canvas absolute -bottom-0.5 -right-0.5" />
            </div>
            <div>
              <div className="text-[13px] font-bold tracking-[-0.02em] text-ink-primary leading-tight">
                RepoGraph
              </div>
              <div className="text-[11px] font-mono text-ink-muted leading-tight mt-0.5">
                Design System
              </div>
            </div>
          </button>
        </div>

        <nav aria-label="Design System Sections" className="flex-1 px-4 space-y-0.5 overflow-y-auto">
          {NAV_SECTIONS.map(({ id, label }) => {
            const active = activeSection === id;
            return (
              <a
                key={id}
                href={`#${id}`}
                onClick={() => setActiveSection(id)}
                className={`flex items-center px-3 py-1.5 rounded-[var(--radius-sm)] text-[13px] transition-colors relative ${
                  active
                    ? 'text-ink-primary font-medium bg-cobalt-600/18'
                    : 'text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.03]'
                }`}
              >
                {active && (
                  <span
                    className="absolute left-0 top-1.5 bottom-1.5 w-[2px] rounded-full bg-cobalt-400"
                    aria-hidden="true"
                  />
                )}
                <span>{label}</span>
              </a>
            );
          })}
        </nav>

        <div className="p-4 border-t border-border-hairline space-y-1">
          <button
            id="rail-copy-tokens-btn"
            type="button"
            onClick={copyCssSnippet}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[var(--radius-sm)] text-xs text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors cursor-pointer"
          >
            {copiedKey === 'css-tokens' ? (
              <RiCheckLine className="w-3.5 h-3.5 text-signal-400" />
            ) : (
              <RiFileCopyLine className="w-3.5 h-3.5" />
            )}
            <span>{copiedKey === 'css-tokens' ? 'Tokens copied' : 'Copy CSS tokens'}</span>
          </button>
          <button
            id="rail-back-explorer-btn"
            type="button"
            onClick={navigateHome}
            className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-[var(--radius-sm)] text-xs text-ink-muted hover:text-ink-primary hover:bg-navy-50/[0.04] transition-colors cursor-pointer"
          >
            <RiArrowLeftLine className="w-3.5 h-3.5" />
            <span>Back to Explorer</span>
          </button>
        </div>
      </aside>

      {/* Main Editorial Showcase */}
      <main className="flex-1 min-w-0">
        {/* Mobile Header (desktop relies on quiet left rail) */}
        <header className="lg:hidden sticky top-0 z-30 h-13 px-5 border-b border-border-hairline bg-canvas/90 backdrop-blur-md flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => navigate('/')}
            className="flex items-center gap-2 cursor-pointer hover:opacity-90 transition-opacity"
          >
            <span className="w-6 h-6 rounded-[6px] bg-cobalt-600 text-navy-50 inline-flex items-center justify-center">
              <RiGitRepositoryCommitsFill className="w-3.5 h-3.5" />
            </span>
            <span className="text-xs font-semibold text-ink-primary">RepoGraph / Design</span>
          </button>
          <Button size="xs" variant="outline" onClick={navigateHome}>
            Explorer
          </Button>
        </header>

        <div className="max-w-[1040px] mx-auto px-6 sm:px-10 lg:px-14 py-12 lg:py-16 space-y-20">
          {/* HERO */}
          <header className="space-y-5 pb-12 border-b border-border-hairline">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
                RepoGraph / Visual Foundation v2.0
              </span>
              <div className="flex items-center gap-2">
                <Button
                  id="copy-css-tokens-btn"
                  variant="outline"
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
                  {copiedKey === 'css-tokens' ? 'Copied' : 'Copy CSS Tokens'}
                </Button>
                <Button
                  id="open-explorer-btn"
                  variant="ghost"
                  size="sm"
                  leadingIcon={<RiNodeTree className="w-3.5 h-3.5" />}
                  onClick={navigateHome}
                >
                  Open Explorer
                </Button>
              </div>
            </div>

            <div className="space-y-3 max-w-2xl">
              <h1 className="text-3xl sm:text-[40px] font-bold tracking-[-0.03em] leading-[1.1] text-ink-primary">
                Design System
              </h1>
              <p className="text-[15px] text-ink-secondary leading-[1.6]">
                Quiet dark-first visual architecture anchored on{' '}
                <code className="text-ink-primary text-[13px]">#070D21</code> Abyss and{' '}
                <code className="text-ink-primary text-[13px]">#0F1B43</code> Midnight Navy, paired
                with desaturated hairline rules, <strong className="font-semibold text-ink-primary">Plus Jakarta Sans</strong>, and{' '}
                <strong className="font-semibold text-ink-primary">Remix Icons</strong>. Signal Green
                leads primary actions; Royal Cobalt provides subtle brand and focus emphasis.
              </p>
            </div>
          </header>

          {/* 01 / COLOR PALETTE */}
          <section id="palette" className="scroll-mt-10 space-y-10">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] text-ink-muted">01</div>
              <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                Color Palette &amp; Restraint Budget
              </h2>
              <p className="text-sm text-ink-secondary max-w-2xl">
                Ninety percent of the viewport stays in Abyss and Midnight Navy with desaturated
                neutral ink. Signal Green and Royal Cobalt stay scarce so focal points hold weight.
              </p>
            </div>

            {/* 4 Clean Monolith Anchor Swatches (no heavy outer box-in-box) */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {CORE_PALETTE.map((swatch) => {
                const isCopied = copiedKey === swatch.id;
                return (
                  <button
                    key={swatch.id}
                    type="button"
                    onClick={() => handleCopy(swatch.id, swatch.hex)}
                    className="group text-left flex flex-col gap-3 cursor-pointer focus-visible:outline-none"
                  >
                    <div
                      className="h-40 w-full rounded-[12px] p-4 flex flex-col justify-between border border-navy-50/12 group-hover:border-navy-50/25 transition-colors shadow-[var(--shadow-panel)]"
                      style={{ backgroundColor: swatch.hex }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-[10px] text-navy-50/75">
                          {swatch.budget}
                        </span>
                        <span className="text-navy-50/70">
                          {swatch.locked ? (
                            <RiLock2Fill className="w-3.5 h-3.5" />
                          ) : (
                            <RiLockUnlockLine className="w-3.5 h-3.5" />
                          )}
                        </span>
                      </div>

                      <div className="flex items-end justify-between gap-2">
                        <div>
                          <div className="font-mono text-base font-semibold tracking-tight text-navy-50">
                            {swatch.hex}
                          </div>
                          <div className="font-mono text-[10px] text-navy-50/60 mt-0.5">
                            {swatch.contrastLabel}
                          </div>
                        </div>
                        <span className="text-navy-50/75 group-hover:text-navy-50 transition-colors">
                          {isCopied ? (
                            <RiCheckLine className="w-4 h-4" />
                          ) : (
                            <RiFileCopyLine className="w-3.5 h-3.5 opacity-60 group-hover:opacity-100" />
                          )}
                        </span>
                      </div>
                    </div>

                    <div className="px-0.5 space-y-1">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-[13px] font-semibold text-ink-primary">
                          {swatch.name}
                        </span>
                        <span className="font-mono text-[11px] text-ink-muted">{swatch.role}</span>
                      </div>
                      <p className="text-xs text-ink-muted leading-relaxed">{swatch.usage}</p>
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Seamless Continuous Tonal Strips */}
            <div className="pt-4 border-t border-border-hairline space-y-7">
              <ContinuousScaleStrip
                title="Abyss & Midnight Scale"
                note="Surfaces, chrome, and desaturated cool-slate ink"
                steps={NAVY_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
              <ContinuousScaleStrip
                title="Signal Green Scale"
                note="Primary CTA, verified ready status, code target highlight"
                steps={SIGNAL_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
              <ContinuousScaleStrip
                title="Royal Cobalt Scale"
                note="Brand mark, AI secondary CTA, translucent tints, focus rings"
                steps={COBALT_SCALE}
                copiedKey={copiedKey}
                onCopy={handleCopy}
              />
            </div>

            {/* Semantic Diagnostic Accents — clean hairline-divided columns */}
            <div className="pt-4 border-t border-border-hairline">
              <div className="text-xs font-medium text-ink-muted mb-4">
                Semantic Diagnostic &amp; Graph Accents
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-border-hairline">
                {SEMANTIC_ACCENTS.map((accent) => (
                  <div
                    key={accent.token}
                    className="py-4 md:py-0 md:px-6 first:pt-0 first:md:pl-0 last:pb-0 last:md:pr-0 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: accent.hex }}
                        />
                        <span className="text-[13px] font-semibold text-ink-primary">
                          {accent.name}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleCopy(accent.token, accent.hex)}
                        className="font-mono text-[11px] text-ink-muted hover:text-ink-primary transition-colors cursor-pointer"
                      >
                        {copiedKey === accent.token ? 'Copied' : accent.hex}
                      </button>
                    </div>
                    <div className="text-[11px] text-ink-secondary">{accent.role}</div>
                    <p className="text-xs text-ink-muted leading-relaxed">{accent.usage}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* 02 / SURFACES & INK */}
          <section id="surfaces" className="scroll-mt-10 pt-10 border-t border-border-hairline space-y-8">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] text-ink-muted">02</div>
              <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                Surfaces, Ink &amp; Hairline Rules
              </h2>
              <p className="text-sm text-ink-secondary max-w-2xl">
                Five subtle navy luminance steps separate depth without heavy borders. Translucent
                white hairlines and desaturated silver-slate ink keep chrome quiet.
              </p>
            </div>

            {/* 5-Step Seamless Surface Spectrum */}
            <div className="grid grid-cols-1 sm:grid-cols-5 rounded-[10px] overflow-hidden border border-border-hairline">
              {SURFACE_LAYERS.map((layer) => (
                <div
                  key={layer.level}
                  className="p-4 flex flex-col justify-between gap-6 border-b sm:border-b-0 sm:border-r last:border-0 border-border-hairline min-h-[150px]"
                  style={{ backgroundColor: layer.hex }}
                >
                  <div className="flex items-center justify-between font-mono text-[10px] text-ink-muted">
                    <span>{layer.level}</span>
                    <span>{layer.hex}</span>
                  </div>
                  <div className="space-y-1">
                    <div className="text-[13px] font-semibold text-ink-primary">{layer.name}</div>
                    <p className="text-[11px] text-ink-muted leading-relaxed">{layer.usage}</p>
                  </div>
                </div>
              ))}
            </div>

            {/* Ink & Border Spec Table (flush, no box) */}
            <div className="divide-y divide-border-hairline border-y border-border-hairline">
              {INK_AND_BORDERS.map((row) => {
                const isBorder = row.token.startsWith('border-');
                return (
                  <div
                    key={row.token}
                    className="py-3 grid grid-cols-1 sm:grid-cols-12 items-center gap-2 sm:gap-4 text-xs"
                  >
                    <div className="sm:col-span-3 flex items-center gap-3">
                      {isBorder ? (
                        <span
                          className="w-7 h-5 rounded-[4px] bg-surface-subtle shrink-0"
                          style={{ border: `1px solid ${row.value}` }}
                        />
                      ) : (
                        <span
                          className="w-7 h-5 rounded-[4px] border border-border-hairline shrink-0"
                          style={{ backgroundColor: row.value }}
                        />
                      )}
                      <span className="font-medium text-ink-primary">{row.name}</span>
                    </div>
                    <div className="sm:col-span-3 font-mono text-[11px] text-ink-secondary">
                      {row.token}
                    </div>
                    <div className="sm:col-span-3 font-mono text-[11px] text-ink-muted">
                      {row.value}
                    </div>
                    <div className="sm:col-span-3 text-ink-muted">{row.note}</div>
                  </div>
                );
              })}
            </div>
          </section>

          {/* 03 / TYPOGRAPHY */}
          <section id="typography" className="scroll-mt-10 pt-10 border-t border-border-hairline space-y-8">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] text-ink-muted">03</div>
              <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                Typography
              </h2>
              <p className="text-sm text-ink-secondary max-w-2xl">
                Plus Jakarta Sans handles all interface copy with tight negative tracking on display
                and headings. JetBrains Mono with tabular numerals aligns routes, line numbers, and
                graph latency.
              </p>
            </div>

            {/* Flush Editorial Type Scale */}
            <div className="divide-y divide-border-hairline border-y border-border-hairline">
              {[
                {
                  role: 'Display',
                  spec: '32 / 1.12 • 700 • -0.03em',
                  sample: 'Cross-Repository Blast Radius',
                  cls: 'text-[32px] font-bold leading-[1.12] tracking-[-0.03em] text-ink-primary',
                },
                {
                  role: 'Heading 1',
                  spec: '22 / 1.25 • 700 • -0.02em',
                  sample: 'Architectural Diagnostics Overview',
                  cls: 'text-[22px] font-bold leading-[1.25] tracking-[-0.02em] text-ink-primary',
                },
                {
                  role: 'Heading 2',
                  spec: '16 / 1.35 • 600 • -0.015em',
                  sample: 'Impacted Repositories & Contract Bridges',
                  cls: 'text-base font-semibold leading-[1.35] tracking-[-0.015em] text-ink-primary',
                },
                {
                  role: 'Body',
                  spec: '14 / 1.60 • 400 • 0em',
                  sample:
                    'Traces N-hop upstream callers and downstream handlers across Python and TypeScript AST boundaries.',
                  cls: 'text-sm font-normal leading-[1.6] text-ink-secondary',
                },
                {
                  role: 'Label / Eyebrow',
                  spec: '11 / 1.30 • 600 • +0.08em',
                  sample: 'ARCHITECTURAL DIAGNOSTICS',
                  cls: 'text-[11px] font-semibold uppercase tracking-[0.08em] text-ink-muted',
                },
                {
                  role: 'Mono Telemetry',
                  spec: '12 / 1.50 • JetBrains Mono • tabular-nums',
                  sample: 'POST /api/v1/invoices   30 nodes   24 edges   14.08ms',
                  cls: 'text-xs font-mono tabular-nums text-ink-primary',
                },
              ].map((row) => (
                <div
                  key={row.role}
                  className="py-5 grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-6 items-baseline"
                >
                  <div className="md:col-span-3 space-y-0.5">
                    <div className="text-xs font-medium text-ink-primary">{row.role}</div>
                    <div className="font-mono text-[11px] text-ink-muted">{row.spec}</div>
                  </div>
                  <div className={`md:col-span-9 ${row.cls}`}>{row.sample}</div>
                </div>
              ))}
            </div>

            {/* Quiet Weight Row */}
            <div className="flex flex-wrap items-center justify-between gap-6 text-sm">
              {[
                { label: 'Regular', weight: '400', cls: 'font-normal text-ink-secondary' },
                { label: 'Medium', weight: '500', cls: 'font-medium text-ink-secondary' },
                { label: 'SemiBold', weight: '600', cls: 'font-semibold text-ink-primary' },
                { label: 'Bold', weight: '700', cls: 'font-bold text-ink-primary' },
                { label: 'ExtraBold', weight: '800', cls: 'font-extrabold text-ink-primary' },
              ].map((w) => (
                <div key={w.weight} className="flex items-baseline gap-2.5">
                  <span className={`text-lg ${w.cls}`}>Aa</span>
                  <span className={`text-xs ${w.cls}`}>{w.label}</span>
                  <span className="font-mono text-[11px] text-ink-muted">{w.weight}</span>
                </div>
              ))}
            </div>
          </section>

          {/* 04 / REMIX ICONS */}
          <section id="icons" className="scroll-mt-10 pt-10 border-t border-border-hairline space-y-6">
            <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
              <div className="space-y-1.5 max-w-md">
                <div className="font-mono text-[11px] text-ink-muted">04</div>
                <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                  Remix Icons
                </h2>
                <p className="text-sm text-ink-secondary">
                  Line icons for controls and navigation; Fill icons for status signals and active
                  marks. Click any cell to copy its import.
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <SearchInput
                  value={iconQuery}
                  onChange={(e) => setIconQuery(e.target.value)}
                  onClear={() => setIconQuery('')}
                  placeholder="Filter icons..."
                  className="w-44"
                />
                <SegmentedControl
                  value={iconFilter}
                  onChange={setIconFilter}
                  tone="navy"
                  options={[
                    { value: 'all', label: 'All' },
                    { value: 'line', label: 'Line' },
                    { value: 'fill', label: 'Fill' },
                  ]}
                />
              </div>
            </div>

            {/* Single Hairline Matrix (zero individual bordered boxes) */}
            <div className="rounded-[10px] border border-border-hairline overflow-hidden bg-border-hairline grid grid-cols-2 sm:grid-cols-4 gap-px">
              {filteredIcons.map(({ name, style, domain, Icon }) => {
                const isCopied = copiedKey === name;
                return (
                  <button
                    key={name}
                    type="button"
                    onClick={() =>
                      handleCopy(name, `import { ${name} } from '@remixicon/react';`)
                    }
                    className="group bg-canvas hover:bg-surface-subtle px-4 py-4 text-left transition-colors cursor-pointer flex items-center gap-3 focus-visible:outline-none focus-visible:bg-surface"
                  >
                    <Icon
                      className={`w-[18px] h-[18px] shrink-0 transition-colors ${
                        style === 'fill'
                          ? 'text-cobalt-300 group-hover:text-cobalt-200'
                          : 'text-ink-secondary group-hover:text-ink-primary'
                      }`}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-medium text-ink-primary truncate">{domain}</div>
                      <div className="mt-0.5 font-mono text-[10px] text-ink-muted truncate">
                        {isCopied ? 'Copied import' : name}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </section>

          {/* 05 / INTERACTIVE UI PRIMITIVES */}
          <section id="components" className="scroll-mt-10 pt-10 border-t border-border-hairline space-y-10">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] text-ink-muted">05</div>
              <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                UI Primitives
              </h2>
              <p className="text-sm text-ink-secondary max-w-2xl">
                Interactive components from <code className="text-ink-primary text-xs">components/ui</code>.
                One primary green action leads each context; secondary controls recede cleanly into
                Midnight Navy and hairline outlines.
              </p>
            </div>

            {/* Row 1: Buttons */}
            <div className="space-y-3">
              <div className="flex items-baseline justify-between">
                <h3 className="text-[13px] font-semibold text-ink-primary">Buttons</h3>
                <span className="text-xs text-ink-muted">Hierarchy: Primary → Cobalt → Secondary → Ghost</span>
              </div>
              <div className="p-6 rounded-[10px] bg-surface-subtle border border-border-hairline space-y-5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <Button variant="primary" leadingIcon={<RiAddLine className="w-4 h-4" />}>
                    Add Repository
                  </Button>
                  <Button variant="cobalt" leadingIcon={<RiSparkling2Fill className="w-3.5 h-3.5" />}>
                    Generate AI Brief
                  </Button>
                  <Button variant="cobalt-soft">All Repos (2)</Button>
                  <Button variant="secondary" leadingIcon={<RiRefreshLine className="w-3.5 h-3.5" />}>
                    Re-Index
                  </Button>
                  <Button variant="outline" leadingIcon={<RiRestartLine className="w-3.5 h-3.5" />}>
                    Overview
                  </Button>
                  <Button variant="ghost">Cancel</Button>
                  <Button variant="danger" leadingIcon={<RiDeleteBinLine className="w-3.5 h-3.5" />}>
                    Remove
                  </Button>
                </div>

                <div className="pt-4 border-t border-border-hairline flex flex-wrap items-center gap-2.5">
                  <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-ink-muted mr-2">
                    Scale
                  </span>
                  <Button size="xs" variant="secondary">
                    XS
                  </Button>
                  <Button size="sm" variant="secondary">
                    SM
                  </Button>
                  <Button size="md" variant="secondary">
                    MD
                  </Button>
                  <Button size="lg" variant="secondary">
                    LG
                  </Button>
                  <Button size="icon" variant="outline" aria-label="Fit to screen">
                    <RiExpandDiagonalLine className="w-3.5 h-3.5" />
                  </Button>
                  <Button
                    size="sm"
                    variant="cobalt-soft"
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
            </div>

            {/* Row 2: Badges & Controls */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
              <div className="space-y-3">
                <h3 className="text-[13px] font-semibold text-ink-primary">
                  Badges &amp; Status Indicators
                </h3>
                <div className="p-5 rounded-[10px] bg-surface-subtle border border-border-hairline space-y-5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="signal" icon={<RiCheckboxCircleFill className="w-3 h-3" />}>
                      Ready
                    </Badge>
                    <Badge variant="cobalt" icon={<RiSparkling2Fill className="w-3 h-3" />}>
                      Antigravity AI
                    </Badge>
                    <Badge variant="amber" icon={<RiLinkM className="w-3 h-3" />}>
                      5 Cross-Repo
                    </Badge>
                    <Badge variant="crimson" icon={<RiErrorWarningFill className="w-3 h-3" />}>
                      High Risk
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

                  <div className="pt-4 border-t border-border-hairline flex flex-wrap items-center gap-5">
                    <StatusDot state="ready" label="Ready" />
                    <StatusDot state="indexing" label="Indexing" />
                    <StatusDot state="failed" label="Failed" />
                    <StatusDot state="idle" label="Idle" />
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <h3 className="text-[13px] font-semibold text-ink-primary">
                  Navigation Controls &amp; Depth
                </h3>
                <div className="p-5 rounded-[10px] bg-surface-subtle border border-border-hairline space-y-4">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <SegmentedControl
                      value={direction}
                      onChange={setDirection}
                      tone="navy"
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

                  <div className="flex items-center gap-3 px-3 py-2 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline">
                    <span className="text-xs text-ink-muted">Hop Depth</span>
                    <input
                      type="range"
                      min={1}
                      max={6}
                      value={depth}
                      onChange={(e) => setDepth(Number(e.target.value))}
                      className="rg-slider flex-1"
                    />
                    <span className="w-5 text-right font-mono text-xs font-semibold tabular-nums text-ink-primary">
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
              </div>
            </div>

            {/* Row 3: Form Controls & Left-Accent System Alerts */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
              <div className="space-y-3">
                <h3 className="text-[13px] font-semibold text-ink-primary">Form Inputs</h3>
                <div className="p-5 rounded-[10px] bg-surface-subtle border border-border-hairline space-y-4">
                  <div>
                    <FieldLabel htmlFor="ds-search">Global Symbol Search</FieldLabel>
                    <SearchInput
                      id="ds-search"
                      placeholder="Search symbols, routes, files..."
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
                        leadingIcon={<RiGitRepositoryLine className="w-3.5 h-3.5 text-signal-400" />}
                      />
                      <FieldMessage tone="success">Slug available</FieldMessage>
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
                      Use https://, git@, or file:/// scheme.
                    </FieldMessage>
                  </div>

                  <div>
                    <FieldLabel htmlFor="ds-change" optional>
                      Proposed Change Context
                    </FieldLabel>
                    <Textarea
                      id="ds-change"
                      rows={2}
                      placeholder="Describe schema or route modifications for AI analysis..."
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-[13px] font-semibold text-ink-primary">System Banners</h3>
                  {!showBanner && (
                    <Button size="xs" variant="ghost" onClick={() => setShowBanner(true)}>
                      Restore dismissed
                    </Button>
                  )}
                </div>
                <div className="space-y-2.5">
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
              </div>
            </div>
          </section>

          {/* 06 / UNIFIED WORKSPACE BLUEPRINT */}
          <section id="blueprint" className="scroll-mt-10 pt-10 border-t border-border-hairline space-y-6 pb-8">
            <div className="space-y-1.5">
              <div className="font-mono text-[11px] text-ink-muted">06</div>
              <h2 className="text-xl font-bold tracking-[-0.02em] text-ink-primary">
                Workspace Blueprint
              </h2>
              <p className="text-sm text-ink-secondary max-w-2xl">
                Unified preview of the refactored RepoGraph explorer: quiet shell chrome, hairline
                separators, single Signal Green primary action, and live switchable Inspector pane.
              </p>
            </div>

            {/* Single Unified Application Window Frame */}
            <div className="rounded-[12px] border border-border-subtle bg-canvas overflow-hidden shadow-[var(--shadow-modal)]">
              {/* Top Navigation Shell */}
              <div className="h-13 px-4 bg-shell border-b border-border-hairline flex items-center justify-between gap-3 overflow-x-auto">
                <div className="flex items-center gap-3.5 shrink-0">
                  <div className="flex items-center gap-2">
                    <div className="w-7 h-7 rounded-[7px] bg-cobalt-600 border border-cobalt-400/40 flex items-center justify-center text-navy-50">
                      <RiGitRepositoryCommitsFill className="w-3.5 h-3.5" />
                    </div>
                    <span className="text-[13px] font-bold tracking-[-0.02em] text-ink-primary">
                      RepoGraph
                    </span>
                  </div>

                  <div className="h-4 w-px bg-border-hairline" />

                  <button
                    type="button"
                    className="flex items-center justify-between gap-3 w-56 px-2.5 py-1 rounded-[var(--radius-sm)] bg-canvas border border-border-subtle hover:border-border-strong text-left transition-colors cursor-pointer"
                  >
                    <span className="flex items-center gap-2 text-xs text-ink-muted truncate">
                      <RiSearchLine className="w-3.5 h-3.5 shrink-0" />
                      <span>Search symbols...</span>
                    </span>
                    <Kbd>⌘K</Kbd>
                  </button>

                  <div className="flex items-center gap-1">
                    {[
                      { id: 'all', label: 'All Repos', dot: null },
                      { id: 'billing', label: 'billing-api', dot: '#389440' },
                      { id: 'portal', label: 'web-portal', dot: '#4C51DE' },
                    ].map((pill) => {
                      const active = activeRepoFilter === pill.id;
                      return (
                        <button
                          key={pill.id}
                          type="button"
                          onClick={() => setActiveRepoFilter(pill.id)}
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[6px] text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
                            active
                              ? 'bg-cobalt-600/22 text-ink-primary border border-cobalt-400/30'
                              : 'text-ink-muted hover:text-ink-primary border border-transparent hover:bg-navy-50/[0.04]'
                          }`}
                        >
                          {pill.dot && (
                            <span
                              className="w-1.5 h-1.5 rounded-full"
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
                  size="xs"
                  variant="primary"
                  leadingIcon={<RiAddLine className="w-3.5 h-3.5" />}
                >
                  Add Repository
                </Button>
              </div>

              {/* 3-Pane Explorer Split */}
              <div className="grid grid-cols-1 lg:grid-cols-12 min-h-[430px] divide-y lg:divide-y-0 lg:divide-x divide-border-hairline">
                {/* Left Sidebar Pane */}
                <div className="lg:col-span-3 bg-shell flex flex-col divide-y divide-border-hairline">
                  <div className="p-3.5 space-y-2">
                    <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted px-1">
                      <span>Repositories</span>
                      <span className="font-mono tabular-nums">2</span>
                    </div>

                    <div className="space-y-1">
                      {[
                        { name: 'billing-api', color: '#389440', meta: '32 nodes · 7 routes' },
                        { name: 'web-portal', color: '#4C51DE', meta: '15 nodes · 0 routes' },
                      ].map((repo) => (
                        <div
                          key={repo.name}
                          className="px-2.5 py-2 rounded-[var(--radius-sm)] hover:bg-surface-subtle transition-colors flex items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span
                                className="w-2 h-2 rounded-full shrink-0"
                                style={{ backgroundColor: repo.color }}
                              />
                              <span className="text-xs font-medium text-ink-primary truncate">
                                {repo.name}
                              </span>
                            </div>
                            <div className="mt-0.5 pl-4 font-mono text-[10px] tabular-nums text-ink-muted">
                              {repo.meta}
                            </div>
                          </div>
                          <StatusDot state="ready" />
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="p-3.5 space-y-2.5 flex-1">
                    <div className="flex items-center justify-between text-[10px] font-semibold uppercase tracking-[0.08em] text-ink-muted px-1">
                      <span>Bridges</span>
                      <span className="font-mono tabular-nums">5</span>
                    </div>

                    <div className="space-y-1.5">
                      {[
                        {
                          route: 'POST /api/v1/invoices',
                          pair: 'createInvoice → create_invoice',
                          active: true,
                        },
                        {
                          route: 'GET /api/v1/invoices',
                          pair: 'fetchInvoices → list_invoices',
                          active: false,
                        },
                        {
                          route: 'POST /api/v1/invoices/:param/pay',
                          pair: 'payInvoice → pay_invoice',
                          active: false,
                        },
                      ].map((b) => (
                        <div
                          key={b.route}
                          className={`px-2.5 py-2 rounded-[var(--radius-sm)] border transition-colors cursor-pointer ${
                            b.active
                              ? 'bg-surface border-border-subtle'
                              : 'bg-transparent border-transparent hover:bg-surface-subtle'
                          }`}
                        >
                          <div className="flex items-center gap-1.5 font-mono text-[11px] text-bridge-300 truncate">
                            <RiLinkM className="w-3 h-3 shrink-0 text-bridge-400" />
                            <span className="truncate">{b.route}</span>
                          </div>
                          <div className="mt-0.5 font-mono text-[10px] text-ink-muted truncate">
                            {b.pair}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Center Graph Canvas Pane */}
                <div className="lg:col-span-5 bg-canvas p-4 flex flex-col justify-between gap-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="inline-flex items-center gap-2.5 px-2.5 py-1 rounded-[var(--radius-sm)] bg-surface/90 border border-border-subtle text-xs">
                      <span className="inline-flex items-center gap-1.5 font-medium text-ink-primary">
                        <RiFocus3Fill className="w-3.5 h-3.5 text-bridge-400" />
                        Blast Radius
                      </span>
                      <span className="font-mono text-[10px] tabular-nums text-ink-muted">
                        6n · 5e · <span className="text-bridge-300">1 bridge</span>
                      </span>
                    </div>
                    <span className="font-mono text-[10px] tabular-nums text-ink-muted">
                      12.4ms
                    </span>
                  </div>

                  {/* Clean SVG Specimen */}
                  <div className="w-full py-2">
                    <svg
                      viewBox="0 0 460 175"
                      className="w-full h-[170px]"
                      role="img"
                      aria-label="Workspace graph canvas preview"
                    >
                      <defs>
                        <marker
                          id="bp-arrow"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="5.5"
                          markerHeight="5.5"
                          orient="auto-start-reverse"
                        >
                          <path d="M 0 1 L 10 5 L 0 9 z" fill="#4A5B8F" />
                        </marker>
                        <marker
                          id="bp-bridge"
                          viewBox="0 0 10 10"
                          refX="8"
                          refY="5"
                          markerWidth="5.5"
                          markerHeight="5.5"
                          orient="auto-start-reverse"
                        >
                          <path d="M 0 1 L 10 5 L 0 9 z" fill="#EAB33F" />
                        </marker>
                      </defs>

                      <line
                        x1="62"
                        y1="82"
                        x2="132"
                        y2="82"
                        stroke="#4A5B8F"
                        strokeWidth="1.5"
                        markerEnd="url(#bp-arrow)"
                      />
                      <line
                        x1="168"
                        y1="82"
                        x2="262"
                        y2="82"
                        stroke="#EAB33F"
                        strokeWidth="2"
                        strokeDasharray="6 4"
                        markerEnd="url(#bp-bridge)"
                      />
                      <line
                        x1="302"
                        y1="82"
                        x2="366"
                        y2="46"
                        stroke="#4A5B8F"
                        strokeWidth="1.5"
                        markerEnd="url(#bp-arrow)"
                      />
                      <line
                        x1="302"
                        y1="82"
                        x2="366"
                        y2="118"
                        stroke="#4A5B8F"
                        strokeWidth="1.5"
                        markerEnd="url(#bp-arrow)"
                      />

                      <rect
                        x="176"
                        y="56"
                        width="80"
                        height="16"
                        rx="4"
                        fill="#0F1B43"
                        stroke="rgba(234, 179, 63, 0.4)"
                        strokeWidth="1"
                      />
                      <text
                        x="216"
                        y="67"
                        textAnchor="middle"
                        fill="#F4CC74"
                        fontSize="7.5"
                        fontFamily="JetBrains Mono Variable, monospace"
                      >
                        POST /invoices
                      </text>

                      {/* UI Component */}
                      <rect
                        x="30"
                        y="66"
                        width="32"
                        height="32"
                        rx="8"
                        fill="#4C51DE"
                        stroke="#F2994A"
                        strokeWidth="2.5"
                      />
                      <text
                        x="46"
                        y="113"
                        textAnchor="middle"
                        fill="#AEB6C8"
                        fontSize="9.5"
                        fontWeight="500"
                      >
                        InvoiceList
                      </text>

                      {/* Client fn */}
                      <circle
                        cx="150"
                        cy="82"
                        r="16"
                        fill="#4C51DE"
                        stroke="#E96071"
                        strokeWidth="2.5"
                      />
                      <text
                        x="150"
                        y="113"
                        textAnchor="middle"
                        fill="#F5F7FA"
                        fontSize="9.5"
                        fontWeight="600"
                      >
                        createInvoice
                      </text>

                      {/* Target API Endpoint */}
                      <polygon
                        points="282,61 301,71.5 301,92.5 282,103 263,92.5 263,71.5"
                        fill="#389440"
                        stroke="#EAB33F"
                        strokeWidth="3"
                      />
                      <text
                        x="282"
                        y="118"
                        textAnchor="middle"
                        fill="#F5F7FA"
                        fontSize="10"
                        fontWeight="700"
                      >
                        create_invoice
                      </text>

                      {/* Downstream 1 */}
                      <circle
                        cx="384"
                        cy="44"
                        r="14"
                        fill="#389440"
                        stroke="#E96071"
                        strokeWidth="2.2"
                      />
                      <text
                        x="384"
                        y="70"
                        textAnchor="middle"
                        fill="#AEB6C8"
                        fontSize="9"
                      >
                        calculate_tax
                      </text>

                      {/* Downstream 2 */}
                      <circle
                        cx="384"
                        cy="120"
                        r="14"
                        fill="#389440"
                        stroke="#5BAFEF"
                        strokeWidth="2.2"
                      />
                      <text
                        x="384"
                        y="146"
                        textAnchor="middle"
                        fill="#AEB6C8"
                        fontSize="9"
                      >
                        create_record
                      </text>
                    </svg>
                  </div>

                  {/* Minimal Bottom Legend */}
                  <div className="flex flex-wrap items-center gap-3 font-mono text-[10px] text-ink-muted pt-2 border-t border-border-hairline">
                    {BLAST_HOP_TOKENS.map((h) => (
                      <span key={h.hop} className="inline-flex items-center gap-1.5">
                        <span
                          className="w-2 h-2 rounded-full"
                          style={{ backgroundColor: h.hex }}
                        />
                        <span>{h.hop}</span>
                      </span>
                    ))}
                  </div>
                </div>

                {/* Right Switchable Inspector Pane */}
                <div className="lg:col-span-4 bg-shell flex flex-col">
                  <div className="px-4 pt-3 border-b border-border-hairline">
                    <UnderlineTabs
                      activeId={blueprintTab}
                      onChange={setBlueprintTab}
                      className="border-b-0"
                      tabs={[
                        {
                          id: 'code',
                          label: 'Symbol & Code',
                          icon: <RiCodeSSlashLine className="w-3.5 h-3.5" />,
                        },
                        {
                          id: 'ai',
                          label: 'AI Brief',
                          icon: <RiSparkling2Line className="w-3.5 h-3.5" />,
                        },
                      ]}
                    />
                  </div>

                  {blueprintTab === 'code' ? (
                    <div className="flex-1 flex flex-col">
                      <div className="p-4 border-b border-border-hairline space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5">
                            <Badge variant="signal" mono>
                              API
                            </Badge>
                            <span className="font-mono text-[11px] text-ink-muted">
                              billing-api
                            </span>
                          </div>
                          <span className="font-mono text-[10px] tabular-nums text-ink-muted">
                            2 in · 2 out · <span className="text-bridge-300">1 x-repo</span>
                          </span>
                        </div>
                        <div className="text-sm font-semibold text-ink-primary">
                          create_invoice
                        </div>
                        <div className="font-mono text-[11px] text-ink-muted">
                          app/routes/invoices.py:14–18
                        </div>
                      </div>

                      <div className="flex-1 bg-canvas py-3 font-mono text-[11px] leading-[1.65] overflow-x-auto">
                        {SAMPLE_CODE_LINES.map((line) => (
                          <div
                            key={line.no}
                            className={`flex px-3 ${
                              line.highlight
                                ? 'bg-signal-500/10 border-l-2 border-signal-400'
                                : 'border-l-2 border-transparent'
                            }`}
                          >
                            <span className="w-6 shrink-0 select-none text-right pr-2.5 text-ink-subtle tabular-nums">
                              {line.no}
                            </span>
                            <span
                              className={`whitespace-pre ${
                                line.highlight ? 'text-ink-primary' : 'text-ink-muted'
                              }`}
                            >
                              {line.text || ' '}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : (
                    <div className="flex-1 p-4 space-y-4">
                      <div className="flex items-center justify-between gap-2">
                        <Badge variant="crimson" icon={<RiErrorWarningFill className="w-3 h-3" />}>
                          High Risk
                        </Badge>
                        <Badge variant="cobalt" mono>
                          Antigravity AI
                        </Badge>
                      </div>
                      <p className="text-xs text-ink-secondary leading-relaxed">
                        Modifying <code className="text-ink-primary">POST /api/v1/invoices</code>{' '}
                        propagates across <strong className="text-ink-primary">2 repositories</strong>{' '}
                        through 1 cross-repo HTTP contract.
                      </p>
                      <div className="divide-y divide-border-hairline border-y border-border-hairline text-xs">
                        <div className="py-2 flex items-center justify-between">
                          <span className="font-medium text-ink-primary">billing-api</span>
                          <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                            4 symbols · 3 files
                          </span>
                        </div>
                        <div className="py-2 flex items-center justify-between">
                          <span className="font-medium text-ink-primary">web-portal</span>
                          <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                            2 symbols · 2 files
                          </span>
                        </div>
                      </div>
                      <pre className="p-3 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline text-[10px] font-mono text-ink-secondary whitespace-pre-wrap leading-relaxed">
{`- [ ] Update InvoiceCreate schema
- [ ] Sync createInvoice() payload
- [ ] Run billing_service tax tests`}
                      </pre>
                    </div>
                  )}
                </div>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
