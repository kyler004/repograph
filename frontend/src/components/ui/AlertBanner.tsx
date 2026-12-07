import type { ReactNode } from 'react';
import {
  RiAlertFill,
  RiCheckboxCircleFill,
  RiCloseLine,
  RiErrorWarningFill,
  RiInformationFill,
} from '@remixicon/react';

export type AlertTone = 'info' | 'success' | 'warning' | 'danger';

const TONE_STYLES: Record<AlertTone, { container: string; icon: ReactNode; title: string }> = {
  info: {
    container: 'bg-cobalt-900/75 border-cobalt-400/40 text-cobalt-100',
    icon: <RiInformationFill className="w-4 h-4 text-cobalt-300 shrink-0" />,
    title: 'text-navy-50',
  },
  success: {
    container: 'bg-signal-900/80 border-signal-500/40 text-signal-100',
    icon: <RiCheckboxCircleFill className="w-4 h-4 text-signal-400 shrink-0" />,
    title: 'text-signal-100',
  },
  warning: {
    container: 'bg-bridge-900/85 border-bridge-500/45 text-bridge-300',
    icon: <RiAlertFill className="w-4 h-4 text-bridge-400 shrink-0" />,
    title: 'text-bridge-300',
  },
  danger: {
    container: 'bg-crimson-900/85 border-crimson-500/45 text-crimson-300',
    icon: <RiErrorWarningFill className="w-4 h-4 text-crimson-400 shrink-0" />,
    title: 'text-crimson-300',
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
      className={`flex items-start justify-between gap-3 px-3.5 py-2.5 rounded-[var(--radius-md)] border text-xs ${style.container} ${className}`}
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <span className="mt-0.5">{style.icon}</span>
        <div className="min-w-0">
          <div className={`font-semibold ${style.title}`}>{title}</div>
          {description && <p className="mt-0.5 text-xs opacity-90 leading-relaxed">{description}</p>}
        </div>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss alert"
          className="p-0.5 rounded hover:bg-navy-50/10 text-current opacity-75 hover:opacity-100 transition-opacity cursor-pointer"
        >
          <RiCloseLine className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}
