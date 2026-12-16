import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { RiLoader4Line } from '@remixicon/react';
import { apiClient } from './api/client';
import { AddRepoModal } from './components/AddRepoModal';
import { GraphCanvas } from './components/GraphCanvas';
import { InspectorDrawer } from './components/InspectorDrawer';
import { RepoDetailsModal } from './components/RepoDetailsModal';
import { SettingsModal } from './components/SettingsModal';
import { Sidebar } from './components/Sidebar';
import { SymbolSearchModal } from './components/SymbolSearchModal';
import { TopNavBar } from './components/TopNavBar';
import { AlertBanner } from './components/ui';
import { useAuth } from './context/AuthContext';
import { replaceRoute } from './utils/navigation';
import type {
  BlastDirection,
  BlastRadiusMetrics,
  BridgeItem,
  CycleItem,
  DeadSymbolItem,
  DiagTab,
  GraphEdgeItem,
  GraphNodeItem,
  LayoutMode,
  OrphanEndpointItem,
  RepoItem,
  SymbolSearchItem,
} from './types/api';

const DIAG_PAGE_SIZE = 50;

function diagGroupForTab(tab: DiagTab): 'bridges' | 'orphans' | 'cycles' {
  if (tab === 'orphans' || tab === 'dead') return 'orphans';
  return tab;
}

function mergeById<T extends { id: string }>(prev: T[], next: T[]): T[] {
  const seen = new Set(prev.map((item) => item.id));
  const merged = [...prev];
  for (const item of next) {
    if (!seen.has(item.id)) {
      seen.add(item.id);
      merged.push(item);
    }
  }
  return merged;
}

export function App() {
  const { user, isAdmin, loading: authLoading, logout } = useAuth();

  const [repos, setRepos] = useState<RepoItem[]>([]);
  const [selectedRepoFilter, setSelectedRepoFilter] = useState<string | null>(null);

  const [nodes, setNodes] = useState<GraphNodeItem[]>([]);
  const [edges, setEdges] = useState<GraphEdgeItem[]>([]);
  const [metrics, setMetrics] = useState<BlastRadiusMetrics | null>(null);
  const [graphLoading, setGraphLoading] = useState(false);

  const [focusedNodeId, setFocusedNodeId] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [direction, setDirection] = useState<BlastDirection>('both');
  const [depth, setDepth] = useState<number>(3);
  const [layoutMode, setLayoutMode] = useState<LayoutMode>('hierarchical');

  const [activeDiagTab, setActiveDiagTab] = useState<DiagTab>('bridges');
  const [diagRevision, setDiagRevision] = useState(0);
  const [bridges, setBridges] = useState<BridgeItem[]>([]);
  const [orphanedEndpoints, setOrphanedEndpoints] = useState<OrphanEndpointItem[]>([]);
  const [deadSymbols, setDeadSymbols] = useState<DeadSymbolItem[]>([]);
  const [cycles, setCycles] = useState<CycleItem[]>([]);
  const [totalBridges, setTotalBridges] = useState<number | undefined>(undefined);
  const [totalOrphanedEndpoints, setTotalOrphanedEndpoints] = useState<number | undefined>(undefined);
  const [totalDeadSymbols, setTotalDeadSymbols] = useState<number | undefined>(undefined);
  const [totalCycles, setTotalCycles] = useState<number | undefined>(undefined);
  const [hasMoreBridges, setHasMoreBridges] = useState(false);
  const [hasMoreOrphans, setHasMoreOrphans] = useState(false);
  const [hasMoreDead, setHasMoreDead] = useState(false);
  const [hasMoreCycles, setHasMoreCycles] = useState(false);
  const [diagLoading, setDiagLoading] = useState(false);
  const [diagLoadingMore, setDiagLoadingMore] = useState(false);
  const loadedDiagRef = useRef<{ key: string; groups: Set<string> }>({
    key: '',
    groups: new Set(),
  });

  const [searchOpen, setSearchOpen] = useState(false);
  const [addRepoOpen, setAddRepoOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [activeRepoDetailsId, setActiveRepoDetailsId] = useState<string | null>(null);
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const repoOrder = useMemo(() => repos.map((r) => r.name), [repos]);
  const hasActiveJobs = useMemo(
    () => repos.some((r) => r.status === 'pending' || r.status === 'indexing'),
    [repos]
  );

  const loadRepos = useCallback(async () => {
    if (!user) return;
    try {
      const repoList = await apiClient.listRepos();
      setRepos(repoList);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Failed to load workspace data');
    }
  }, [user]);

  const loadDiagnosticsForTab = useCallback(
    async (tab: DiagTab, opts?: { append?: boolean; signal?: AbortSignal }) => {
      if (!user) return;
      const append = opts?.append ?? false;
      const group = diagGroupForTab(tab);
      const scopeKey = `${selectedRepoFilter ?? 'all'}:${diagRevision}`;

      if (!append) {
        if (loadedDiagRef.current.key !== scopeKey) {
          loadedDiagRef.current = { key: scopeKey, groups: new Set() };
        } else if (loadedDiagRef.current.groups.has(group)) {
          return;
        }
      }

      if (append) {
        setDiagLoadingMore(true);
      } else {
        setDiagLoading(true);
      }

      try {
        if (group === 'bridges') {
          const offset = append ? bridges.length : 0;
          const res = await apiClient.getBridges(selectedRepoFilter, {
            limit: DIAG_PAGE_SIZE,
            offset,
            signal: opts?.signal,
          });
          setBridges((prev) => {
            if (!append) return res.bridges;
            const seen = new Set(prev.map((b) => b.edge_id));
            return [...prev, ...res.bridges.filter((b) => !seen.has(b.edge_id))];
          });
          setTotalBridges(res.total_bridges ?? res.bridges.length);
          setHasMoreBridges(Boolean(res.has_more));
        } else if (group === 'orphans') {
          const offset = append
            ? tab === 'orphans'
              ? orphanedEndpoints.length
              : deadSymbols.length
            : 0;
          const res = await apiClient.getOrphans(selectedRepoFilter, {
            limit: DIAG_PAGE_SIZE,
            offset,
            signal: opts?.signal,
          });
          setOrphanedEndpoints((prev) =>
            append ? mergeById(prev, res.orphaned_endpoints) : res.orphaned_endpoints
          );
          setDeadSymbols((prev) =>
            append ? mergeById(prev, res.dead_symbols) : res.dead_symbols
          );
          setTotalOrphanedEndpoints(res.total_orphaned_endpoints ?? res.orphaned_endpoints.length);
          setTotalDeadSymbols(res.total_dead_symbols ?? res.dead_symbols.length);
          setHasMoreOrphans(Boolean(res.has_more_endpoints));
          setHasMoreDead(Boolean(res.has_more_dead_symbols));
        } else {
          const offset = append ? cycles.length : 0;
          const res = await apiClient.getCycles(selectedRepoFilter, {
            limit: DIAG_PAGE_SIZE,
            offset,
            signal: opts?.signal,
          });
          setCycles((prev) => (append ? [...prev, ...res.cycles] : res.cycles));
          setTotalCycles(res.total_cycles ?? res.cycles.length);
          setHasMoreCycles(Boolean(res.has_more));
        }
        loadedDiagRef.current.groups.add(group);
      } catch (err) {
        if ((err as { name?: string })?.name !== 'AbortError') {
          setBannerError(err instanceof Error ? err.message : 'Failed to load diagnostics');
        }
      } finally {
        if (append) {
          setDiagLoadingMore(false);
        } else {
          setDiagLoading(false);
        }
      }
    },
    [
      user,
      selectedRepoFilter,
      diagRevision,
      bridges.length,
      orphanedEndpoints.length,
      deadSymbols.length,
      cycles.length,
    ]
  );

  const loadGraph = useCallback(
    async (signal?: AbortSignal) => {
      if (!user) return;
      setGraphLoading(true);
      setBannerError(null);
      try {
        const data = focusedNodeId
          ? await apiClient.getBlastRadius({ nodeId: focusedNodeId, direction, depth, signal })
          : await apiClient.getOverviewGraph(selectedRepoFilter, signal);
        setNodes(data.nodes);
        setEdges(data.edges);
        setMetrics(data.metrics);
      } catch (err) {
        if ((err as { name?: string })?.name !== 'AbortError') {
          setBannerError(err instanceof Error ? err.message : 'Failed to load dependency graph');
        }
      } finally {
        setGraphLoading(false);
      }
    },
    [user, focusedNodeId, direction, depth, selectedRepoFilter]
  );

  useEffect(() => {
    if (user) {
      loadRepos();
    } else {
      setRepos([]);
      setNodes([]);
      setEdges([]);
      setMetrics(null);
      setBridges([]);
      setOrphanedEndpoints([]);
      setDeadSymbols([]);
      setCycles([]);
      setTotalBridges(undefined);
      setTotalOrphanedEndpoints(undefined);
      setTotalDeadSymbols(undefined);
      setTotalCycles(undefined);
      setHasMoreBridges(false);
      setHasMoreOrphans(false);
      setHasMoreDead(false);
      setHasMoreCycles(false);
      loadedDiagRef.current = { key: '', groups: new Set() };
      setFocusedNodeId(null);
      setSelectedNodeId(null);
      setSettingsOpen(false);
      setAddRepoOpen(false);
      setSearchOpen(false);
    }
  }, [user, loadRepos]);

  // Lazy load active diagnostics tab cleanly when tab, filter, or refresh revision changes
  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    void loadDiagnosticsForTab(activeDiagTab, { append: false, signal: controller.signal });
    return () => controller.abort();
  }, [user, activeDiagTab, selectedRepoFilter, diagRevision, loadDiagnosticsForTab]);

  // Debounce & abort graph queries when view or filter parameters change
  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadGraph(controller.signal);
    }, 120);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [user, loadGraph]);

  // Visibility-aware backoff polling (5s when indexing, 30s idle; paused when hidden)
  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    let timerId: number | null = null;
    let prevActive = hasActiveJobs;
    const intervalMs = hasActiveJobs ? 5000 : 30000;

    const scheduleNext = () => {
      if (cancelled || document.hidden) return;
      timerId = window.setTimeout(runPoll, intervalMs);
    };

    const runPoll = async () => {
      if (cancelled || document.hidden) return;
      try {
        const latest = await apiClient.listRepos();
        if (cancelled) return;
        setRepos(latest);
        const stillRunning = latest.some(
          (r) => r.status === 'pending' || r.status === 'indexing'
        );
        if (prevActive && !stillRunning) {
          setDiagRevision((r) => r + 1);
          void loadGraph();
        }
        prevActive = stillRunning;
      } catch {
        // ignore transient poll errors
      } finally {
        scheduleNext();
      }
    };

    const handleVisibility = () => {
      if (document.hidden) {
        if (timerId !== null) {
          window.clearTimeout(timerId);
          timerId = null;
        }
      } else {
        void runPoll();
      }
    };

    scheduleNext();
    document.addEventListener('visibilitychange', handleVisibility);

    return () => {
      cancelled = true;
      if (timerId !== null) {
        window.clearTimeout(timerId);
      }
      document.removeEventListener('visibilitychange', handleVisibility);
    };
  }, [user, hasActiveJobs, loadGraph]);

  // Global Cmd/Ctrl + K shortcut
  useEffect(() => {
    if (!user) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [user]);

  useEffect(() => {
    if (!authLoading && !user) {
      replaceRoute('/login');
    }
  }, [authLoading, user]);

  if (authLoading) {
    return (
      <div className="h-screen w-screen bg-canvas text-ink-primary flex items-center justify-center">
        <div className="flex items-center gap-2.5 text-xs text-ink-muted">
          <RiLoader4Line className="w-4 h-4 animate-spin text-signal-400" />
          <span>Restoring session...</span>
        </div>
      </div>
    );
  }

  if (!user) {
    return null;
  }

  const handleLogout = async () => {
    await logout();
    replaceRoute('/login');
  };

  const handleFocusNode = (nodeId: string) => {
    setFocusedNodeId(nodeId);
    setSelectedNodeId(nodeId);
    setInspectorCollapsed(false);
  };

  const handleSelectSymbol = (sym: SymbolSearchItem) => {
    handleFocusNode(sym.id);
  };

  const handleReindexRepo = async (repoId: string) => {
    try {
      await apiClient.reindexRepo(repoId);
      await loadRepos();
      setDiagRevision((r) => r + 1);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Re-index trigger failed');
    }
  };

  const activeRepoDetails = repos.find((r) => r.id === activeRepoDetailsId) ?? null;

  const handleDeleteRepo = async (repoId: string) => {
    try {
      await apiClient.deleteRepo(repoId);
      if (selectedRepoFilter === repoId) setSelectedRepoFilter(null);
      if (activeRepoDetailsId === repoId) setActiveRepoDetailsId(null);
      setFocusedNodeId(null);
      setSelectedNodeId(null);
      await loadRepos();
      setDiagRevision((r) => r + 1);
      await loadGraph();
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Failed to delete repository');
    }
  };

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden bg-canvas text-ink-primary">
      <TopNavBar
        user={user}
        repos={repos}
        selectedRepoFilter={selectedRepoFilter}
        onSelectRepoFilter={(rid) => {
          setSelectedRepoFilter(rid);
          setFocusedNodeId(null);
        }}
        onOpenSearch={() => setSearchOpen(true)}
        onOpenAddRepo={() => setAddRepoOpen(true)}
        onOpenSettings={() => setSettingsOpen(true)}
        onLogout={handleLogout}
      />

      {bannerError && (
        <AlertBanner
          tone="danger"
          title={bannerError}
          onDismiss={() => setBannerError(null)}
          className="rounded-none border-x-0 border-t-0"
        />
      )}

      <div className="flex flex-1 min-h-0 overflow-hidden">
        <Sidebar
          isAdmin={isAdmin}
          repos={repos}
          activeDiagTab={activeDiagTab}
          onDiagTabChange={setActiveDiagTab}
          bridges={bridges}
          orphanedEndpoints={orphanedEndpoints}
          deadSymbols={deadSymbols}
          cycles={cycles}
          totalBridges={totalBridges}
          totalOrphanedEndpoints={totalOrphanedEndpoints}
          totalDeadSymbols={totalDeadSymbols}
          totalCycles={totalCycles}
          hasMoreBridges={hasMoreBridges}
          hasMoreOrphans={hasMoreOrphans}
          hasMoreDead={hasMoreDead}
          hasMoreCycles={hasMoreCycles}
          diagLoading={diagLoading}
          diagLoadingMore={diagLoadingMore}
          onLoadMoreDiag={(tab) => void loadDiagnosticsForTab(tab, { append: true })}
          selectedNodeId={selectedNodeId}
          onReindexRepo={handleReindexRepo}
          onDeleteRepo={handleDeleteRepo}
          onSelectRepoDetails={(repo) => setActiveRepoDetailsId(repo.id)}
          onSelectNodeId={handleFocusNode}
        />

        <GraphCanvas
          nodes={nodes}
          edges={edges}
          metrics={metrics}
          repoOrder={repoOrder}
          focusedNodeId={focusedNodeId}
          selectedNodeId={selectedNodeId}
          direction={direction}
          depth={depth}
          layoutMode={layoutMode}
          loading={graphLoading}
          onDirectionChange={setDirection}
          onDepthChange={setDepth}
          onLayoutModeChange={setLayoutMode}
          onSelectNode={(id) => {
            setSelectedNodeId(id);
            setInspectorCollapsed(false);
          }}
          onFocusNode={handleFocusNode}
          onResetOverview={() => setFocusedNodeId(null)}
        />

        <InspectorDrawer
          selectedNodeId={selectedNodeId}
          direction={direction}
          depth={depth}
          isAdmin={isAdmin}
          collapsed={inspectorCollapsed}
          onToggleCollapse={() => setInspectorCollapsed((prev) => !prev)}
          onFocusBlastRadius={handleFocusNode}
        />
      </div>

      <SymbolSearchModal
        open={searchOpen}
        repos={repos}
        onClose={() => setSearchOpen(false)}
        onSelectSymbol={handleSelectSymbol}
      />

      {isAdmin && (
        <AddRepoModal
          open={addRepoOpen}
          onClose={() => setAddRepoOpen(false)}
          onRepoAdded={() => {
            loadRepos();
            setDiagRevision((r) => r + 1);
            loadGraph();
          }}
        />
      )}

      <RepoDetailsModal
        open={activeRepoDetails !== null}
        repo={activeRepoDetails}
        isAdmin={isAdmin}
        onClose={() => setActiveRepoDetailsId(null)}
        onRepoUpdated={() => {
          loadRepos();
          setDiagRevision((r) => r + 1);
          loadGraph();
        }}
      />

      <SettingsModal
        open={settingsOpen}
        user={user}
        onClose={() => setSettingsOpen(false)}
      />
    </div>
  );
}

export default App;
