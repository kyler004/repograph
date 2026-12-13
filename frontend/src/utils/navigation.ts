export function normalizePathname(pathname: string): string {
  if (!pathname || pathname === '/') return '/';
  const trimmed = pathname.replace(/\/+$/, '');
  return trimmed === '' ? '/' : trimmed;
}

export function navigate(path: string, options?: { scrollTop?: boolean }) {
  const [rawPath, hash] = path.split('#');
  const targetUrl = path;

  if (window.location.pathname + window.location.hash !== targetUrl) {
    window.history.pushState({}, '', targetUrl);
    window.dispatchEvent(new PopStateEvent('popstate'));
  }

  if (hash) {
    window.requestAnimationFrame(() => {
      const el = document.getElementById(hash);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    });
    return;
  }

  if (options?.scrollTop !== false && rawPath !== undefined) {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }
}

export function replaceRoute(path: string) {
  if (window.location.pathname !== path) {
    window.history.replaceState({}, '', path);
    window.dispatchEvent(new PopStateEvent('popstate'));
  }
}
