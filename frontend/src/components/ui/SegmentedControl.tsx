import type { ReactNode } from 'react';

export interface SegmentedOption<T extends string> {
  value: T;
  label: string;
  icon?: ReactNode;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  tone = 'signal',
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
      ? 'bg-signal-500 text-navy-50 shadow-[var(--shadow-button)]'
      : tone === 'cobalt'
      ? 'bg-cobalt-600 text-navy-50 shadow-[var(--shadow-button)]'
      : 'bg-surface-raised text-ink-primary border border-border-strong';

  return (
    <div
      className={`inline-flex items-center p-0.5 rounded-[var(--radius-sm)] bg-shell border border-border-subtle ${className}`}
      role="group"
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            onClick={() => onChange(opt.value)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[5px] text-xs font-semibold transition-colors cursor-pointer whitespace-nowrap ${
              active ? activeStyle : 'text-ink-muted hover:text-ink-primary'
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
      className={`flex items-center gap-1 border-b border-border-subtle ${className}`}
      role="tablist"
    >
      {tabs.map((tab) => {
        const active = tab.id === activeId;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.id)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold border-b-2 -mb-px transition-colors cursor-pointer ${
              active
                ? 'border-signal-400 text-ink-primary bg-surface/60'
                : 'border-transparent text-ink-muted hover:text-ink-primary'
            }`}
          >
            {tab.icon && <span className="shrink-0 inline-flex items-center">{tab.icon}</span>}
            <span>{tab.label}</span>
            {typeof tab.count === 'number' && (
              <span
                className={`px-1.5 py-0.5 rounded-[var(--radius-xs)] font-mono text-[10px] tabular-nums ${
                  active ? 'bg-cobalt-600 text-navy-50' : 'bg-canvas text-ink-muted'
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
