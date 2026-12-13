import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { MotionConfig } from 'motion/react';
import App from './App';
import { AuthProvider } from './context/AuthContext';
import { AuthPage } from './pages/AuthPage';
import { DesignSystemPage } from './pages/DesignSystemPage';
import { LandingPage } from './pages/LandingPage';
import { normalizePathname } from './utils/navigation';
import './index.css';

function RootRouter() {
  const [pathname, setPathname] = useState(() => normalizePathname(window.location.pathname));

  useEffect(() => {
    const onPopState = () => setPathname(normalizePathname(window.location.pathname));
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  if (pathname === '/design') {
    return <DesignSystemPage />;
  }

  return (
    <AuthProvider>
      {pathname === '/login' ? (
        <AuthPage />
      ) : pathname === '/app' || pathname.startsWith('/app/') ? (
        <App />
      ) : (
        <LandingPage />
      )}
    </AuthProvider>
  );
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <RootRouter />
    </MotionConfig>
  </StrictMode>
);
