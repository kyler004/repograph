import type { ReactNode } from 'react';

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: ReactNode;
  buttonId?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  tone = 'navy',
  className = '',
}: {
  options: Array<SegmentedOption<T>>;
  value: T;
  onChange: (value: T) => void;
  tone?: 'signal' | 'cobalt' | 'navy';
  className?: string;
}) {
  const activeStyle =
    tone === 'signal'
      ? 'bg-signal-500/20 text-signal-200 border border-signal-400/35'
      : tone === 'cobalt'
      ? 'bg-cobalt-600/28 text-cobalt-100 border border-cobalt-400/35'
      : 'bg-surface text-ink-primary border border-border-subtle shadow-[var(--shadow-button)]';

  return (
    <div
      className={`inline-flex items-center p-0.5 rounded-[var(--radius-sm)] bg-canvas border border-border-hairline ${className}`}
      role="group"
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            id={opt.buttonId}
            type="button"
            onClick={() => onChange(opt.value)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[5px] text-xs font-medium transition-colors cursor-pointer whitespace-nowrap border ${
              active
                ? activeStyle
                : 'border-transparent text-ink-muted hover:text-ink-primary'
            }`}
          >
            {opt.icon && <span className="shrink-0 inline-flex items-center">{opt.icon}</span>}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

export interface TabItem<T extends string> {
  id: T;
  label: string;
  count?: number;
  icon?: ReactNode;
  buttonId?: string;
}

export function UnderlineTabs<T extends string>({
  tabs,
  activeId,
  onChange,
  className = '',
}: {
  tabs: Array<TabItem<T>>;
  activeId: T;
  onChange: (id: T) => void;
  className?: string;
}) {
  return (
    <div
      className={`flex items-center gap-5 border-b border-border-hairline ${className}`}
      role="tablist"
    >
      {tabs.map((tab) => {
        const active = tab.id === activeId;
        return (
          <button
            key={tab.id}
            id={tab.buttonId}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.id)}
            className={`inline-flex items-center gap-1.5 pb-2.5 text-xs font-medium border-b-[1.5px] -mb-px transition-colors cursor-pointer ${
              active
                ? 'border-signal-400 text-ink-primary'
                : 'border-transparent text-ink-muted hover:text-ink-secondary'
            }`}
          >
            {tab.icon && <span className="shrink-0 inline-flex items-center">{tab.icon}</span>}
            <span>{tab.label}</span>
            {typeof tab.count === 'number' && (
              <span
                className={`px-1.5 py-0.5 rounded-[4px] font-mono text-[10px] tabular-nums ${
                  active
                    ? 'bg-navy-50/[0.08] text-ink-primary'
                    : 'bg-navy-50/[0.04] text-ink-muted'
                }`}
              >
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
