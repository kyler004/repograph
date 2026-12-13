import { useCallback, useEffect, useState } from 'react';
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
  GraphEdgeItem,
  GraphNodeItem,
  LayoutMode,
  OrphanEndpointItem,
  RepoItem,
  SymbolSearchItem,
} from './types/api';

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

  const [bridges, setBridges] = useState<BridgeItem[]>([]);
  const [orphanedEndpoints, setOrphanedEndpoints] = useState<OrphanEndpointItem[]>([]);
  const [deadSymbols, setDeadSymbols] = useState<DeadSymbolItem[]>([]);
  const [cycles, setCycles] = useState<CycleItem[]>([]);

  const [searchOpen, setSearchOpen] = useState(false);
  const [addRepoOpen, setAddRepoOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [activeRepoDetailsId, setActiveRepoDetailsId] = useState<string | null>(null);
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const loadMetadata = useCallback(async () => {
    if (!user) return;
    try {
      const [repoList, orphanData, cycleData, bridgeData] = await Promise.all([
        apiClient.listRepos(),
        apiClient.getOrphans(selectedRepoFilter),
        apiClient.getCycles(selectedRepoFilter),
        apiClient.getBridges(),
      ]);
      setRepos(repoList);
      setOrphanedEndpoints(orphanData.orphaned_endpoints);
      setDeadSymbols(orphanData.dead_symbols);
      setCycles(cycleData.cycles);
      setBridges(bridgeData.bridges);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Failed to load workspace data');
    }
  }, [user, selectedRepoFilter]);

  const loadGraph = useCallback(async () => {
    if (!user) return;
    setGraphLoading(true);
    setBannerError(null);
    try {
      const data = focusedNodeId
        ? await apiClient.getBlastRadius({ nodeId: focusedNodeId, direction, depth })
        : await apiClient.getOverviewGraph(selectedRepoFilter);
      setNodes(data.nodes);
      setEdges(data.edges);
      setMetrics(data.metrics);
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Failed to load dependency graph');
    } finally {
      setGraphLoading(false);
    }
  }, [user, focusedNodeId, direction, depth, selectedRepoFilter]);

  useEffect(() => {
    if (user) {
      loadMetadata();
    } else {
      setRepos([]);
      setNodes([]);
      setEdges([]);
      setMetrics(null);
      setFocusedNodeId(null);
      setSelectedNodeId(null);
      setSettingsOpen(false);
      setAddRepoOpen(false);
      setSearchOpen(false);
    }
  }, [user, loadMetadata]);

  useEffect(() => {
    if (user) {
      loadGraph();
    }
  }, [user, loadGraph]);

  // Poll automatically while any repository is pending or indexing
  useEffect(() => {
    if (!user) return;
    const hasActiveJobs = repos.some((r) => r.status === 'pending' || r.status === 'indexing');
    if (!hasActiveJobs) return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await apiClient.listRepos();
        setRepos(latest);
        const stillRunning = latest.some(
          (r) => r.status === 'pending' || r.status === 'indexing'
        );
        if (!stillRunning) {
          await loadMetadata();
          await loadGraph();
        }
      } catch {
        // ignore transient poll errors
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [user, repos, loadMetadata, loadGraph]);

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
      await loadMetadata();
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
      await loadMetadata();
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
          bridges={bridges}
          orphanedEndpoints={orphanedEndpoints}
          deadSymbols={deadSymbols}
          cycles={cycles}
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
          repoOrder={repos.map((r) => r.name)}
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
            loadMetadata();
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
          loadMetadata();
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
