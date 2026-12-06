import { useCallback, useEffect, useState } from 'react';
import { apiClient } from './api/client';
import { AddRepoModal } from './components/AddRepoModal';
import { GraphCanvas } from './components/GraphCanvas';
import { InspectorDrawer } from './components/InspectorDrawer';
import { Sidebar } from './components/Sidebar';
import { SymbolSearchModal } from './components/SymbolSearchModal';
import { TopNavBar } from './components/TopNavBar';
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
  const [inspectorCollapsed, setInspectorCollapsed] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const loadMetadata = useCallback(async () => {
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
  }, [selectedRepoFilter]);

  const loadGraph = useCallback(async () => {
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
  }, [focusedNodeId, direction, depth, selectedRepoFilter]);

  useEffect(() => {
    loadMetadata();
  }, [loadMetadata]);

  useEffect(() => {
    loadGraph();
  }, [loadGraph]);

  // Poll automatically while any repository is pending or indexing
  useEffect(() => {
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
  }, [repos, loadMetadata, loadGraph]);

  // Global Cmd/Ctrl + K shortcut
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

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

  const handleDeleteRepo = async (repoId: string) => {
    try {
      await apiClient.deleteRepo(repoId);
      if (selectedRepoFilter === repoId) setSelectedRepoFilter(null);
      setFocusedNodeId(null);
      setSelectedNodeId(null);
      await loadMetadata();
      await loadGraph();
    } catch (err) {
      setBannerError(err instanceof Error ? err.message : 'Failed to delete repository');
    }
  };

  return (
    <div className="h-screen w-screen flex flex-col overflow-hidden bg-[#0b0f14] text-[#e6edf3]">
      <TopNavBar
        repos={repos}
        selectedRepoFilter={selectedRepoFilter}
        onSelectRepoFilter={(rid) => {
          setSelectedRepoFilter(rid);
          setFocusedNodeId(null);
        }}
        onOpenSearch={() => setSearchOpen(true)}
        onOpenAddRepo={() => setAddRepoOpen(true)}
      />

      {bannerError && (
        <div className="px-4 py-1.5 bg-rose-500/15 border-b border-rose-500/30 text-xs text-rose-300 flex items-center justify-between">
          <span>{bannerError}</span>
          <button
            type="button"
            onClick={() => setBannerError(null)}
            className="text-rose-200 hover:underline cursor-pointer"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-1 min-h-0 overflow-hidden">
        <Sidebar
          repos={repos}
          bridges={bridges}
          orphanedEndpoints={orphanedEndpoints}
          deadSymbols={deadSymbols}
          cycles={cycles}
          onReindexRepo={handleReindexRepo}
          onDeleteRepo={handleDeleteRepo}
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

      <AddRepoModal
        open={addRepoOpen}
        onClose={() => setAddRepoOpen(false)}
        onRepoAdded={() => {
          loadMetadata();
          loadGraph();
        }}
      />
    </div>
  );
}

export default App;
