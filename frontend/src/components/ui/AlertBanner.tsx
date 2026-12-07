import type { ReactNode } from 'react';
import {
  RiAlertFill,
  RiCheckboxCircleFill,
  RiCloseLine,
  RiErrorWarningFill,
  RiInformationFill,
} from '@remixicon/react';

export type AlertTone = 'info' | 'success' | 'warning' | 'danger';

const TONE_STYLES: Record<AlertTone, { strip: string; icon: ReactNode }> = {
  info: {
    strip: 'border-l-cobalt-400',
    icon: <RiInformationFill className="w-4 h-4 text-cobalt-300 shrink-0" />,
  },
  success: {
    strip: 'border-l-signal-400',
    icon: <RiCheckboxCircleFill className="w-4 h-4 text-signal-400 shrink-0" />,
  },
  warning: {
    strip: 'border-l-bridge-400',
    icon: <RiAlertFill className="w-4 h-4 text-bridge-400 shrink-0" />,
  },
  danger: {
    strip: 'border-l-crimson-400',
    icon: <RiErrorWarningFill className="w-4 h-4 text-crimson-400 shrink-0" />,
  },
};

export function AlertBanner({
  tone = 'info',
  title,
  description,
  onDismiss,
  className = '',
}: {
  tone?: AlertTone;
  title: string;
  description?: string;
  onDismiss?: () => void;
  className?: string;
}) {
  const style = TONE_STYLES[tone];
  return (
    <div
      role="status"
      className={`flex items-start justify-between gap-3 px-4 py-3 rounded-[var(--radius-sm)] bg-surface-subtle border border-border-hairline border-l-2 ${style.strip} text-xs ${className}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <span className="mt-0.5">{style.icon}</span>
        <div className="min-w-0">
          <div className="font-semibold text-ink-primary">{title}</div>
          {description && (
            <p className="mt-0.5 text-xs text-ink-secondary leading-relaxed">{description}</p>
          )}
        </div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss alert"
          className="p-0.5 rounded hover:bg-navy-50/[0.06] text-ink-muted hover:text-ink-primary transition-colors cursor-pointer"
        >
          <RiCloseLine className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}
