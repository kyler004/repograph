import { useEffect, useRef } from 'react';
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape';
import dagre from 'cytoscape-dagre';
import fcose from 'cytoscape-fcose';
import { Crosshair, GitBranch, Maximize2, Network, RotateCcw } from 'lucide-react';
import type {
  BlastDirection,
  BlastRadiusMetrics,
  GraphEdgeItem,
  GraphNodeItem,
  LayoutMode,
  NodeType,
} from '../types/api';
import { getHopColor, getRepoColor } from '../utils/graphTheme';

cytoscape.use(dagre);
cytoscape.use(fcose);

interface GraphCanvasProps {
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  metrics: BlastRadiusMetrics | null;
  repoOrder: string[];
  focusedNodeId: string | null;
  selectedNodeId: string | null;
  direction: BlastDirection;
  depth: number;
  layoutMode: LayoutMode;
  loading: boolean;
  onDirectionChange: (dir: BlastDirection) => void;
  onDepthChange: (depth: number) => void;
  onLayoutModeChange: (mode: LayoutMode) => void;
  onSelectNode: (nodeId: string) => void;
  onFocusNode: (nodeId: string) => void;
  onResetOverview: () => void;
}

function getCytoscapeShape(nodeType: NodeType): string {
  switch (nodeType) {
    case 'api_endpoint':
      return 'hexagon';
    case 'component':
      return 'round-rectangle';
    case 'class':
      return 'octagon';
    case 'function':
      return 'ellipse';
    case 'file':
      return 'rectangle';
  }
}

export function GraphCanvas({
  nodes,
  edges,
  metrics,
  repoOrder,
  focusedNodeId,
  selectedNodeId,
  direction,
  depth,
  layoutMode,
  loading,
  onDirectionChange,
  onDepthChange,
  onLayoutModeChange,
  onSelectNode,
  onFocusNode,
  onResetOverview,
}: GraphCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const onSelectRef = useRef(onSelectNode);
  const onFocusRef = useRef(onFocusNode);

  onSelectRef.current = onSelectNode;
  onFocusRef.current = onFocusNode;

  // Initialize Cytoscape instance once
  useEffect(() => {
    if (!containerRef.current) return;

    const cy = cytoscape({
      container: containerRef.current,
      minZoom: 0.15,
      maxZoom: 3.0,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            shape: 'data(shape)' as never,
            'background-color': 'data(repoColor)',
            'border-color': 'data(borderColor)',
            'border-width': 'data(borderWidth)',
            label: 'data(label)',
            color: '#e6edf3',
            'font-size': 11,
            'font-family': 'Inter, sans-serif',
            'font-weight': 500,
            'text-valign': 'bottom',
            'text-margin-y': 6,
            'text-background-color': '#0b0f14',
            'text-background-opacity': 0.85,
            'text-background-padding': '2px',
            'text-max-width': '130px',
            'text-wrap': 'ellipsis',
            width: 34,
            height: 34,
          },
        },
        {
          selector: 'node[isFocused = 1]',
          style: {
            width: 44,
            height: 44,
            'font-weight': 700,
            'font-size': 12,
          },
        },
        {
          selector: 'node:selected',
          style: {
            'border-color': '#2dd4bf',
            'border-width': 4,
            'overlay-color': '#2dd4bf',
            'overlay-opacity': 0.14,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.6,
            'line-color': '#3a4b5f',
            'target-arrow-color': '#4b617a',
            'target-arrow-shape': 'triangle',
            'curve-style': 'bezier',
            'arrow-scale': 0.85,
          },
        },
        {
          selector: 'edge[edgeType = "IMPORTS"]',
          style: {
            width: 1.2,
            'line-style': 'dotted',
            'line-color': '#304053',
            'target-arrow-color': '#3c5067',
          },
        },
        {
          selector: 'edge[edgeType = "INHERITS"]',
          style: {
            width: 1.8,
            'line-color': '#38bdf8',
            'target-arrow-color': '#38bdf8',
            'target-arrow-fill': 'hollow',
          },
        },
        {
          selector: 'edge[isCrossRepo = 1]',
          style: {
            width: 2.4,
            'line-style': 'dashed',
            'line-dash-pattern': [7, 4],
            'line-dash-offset': 0,
            'line-color': '#f59e0b',
            'target-arrow-color': '#f59e0b',
            label: 'data(routeLabel)',
            color: '#fcd34d',
            'font-size': 9,
            'font-family': 'JetBrains Mono, monospace',
            'text-background-color': '#0b0f14',
            'text-background-opacity': 0.9,
            'text-background-padding': '2px',
            'text-rotation': 'autorotate',
          },
        },
      ],
    });

    cy.on('tap', 'node', (evt) => {
      onSelectRef.current(evt.target.id());
    });

    cy.on('dbltap', 'node', (evt) => {
      onFocusRef.current(evt.target.id());
    });

    cyRef.current = cy;

    // Subtle animated dash offset for cross-repo edges
    let offset = 0;
    const interval = window.setInterval(() => {
      if (!cyRef.current) return;
      const crossEdges = cyRef.current.edges('[isCrossRepo = 1]');
      if (crossEdges.length > 0) {
        offset = (offset - 1) % 22;
        crossEdges.style('line-dash-offset', offset);
      }
    }, 90);

    return () => {
      window.clearInterval(interval);
      cy.destroy();
      cyRef.current = null;
    };
  }, []);

  // Update elements & run layout when graph data or layout mode changes
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    const elements: ElementDefinition[] = [];
    const nodeIds = new Set(nodes.map((n) => n.id));

    for (const node of nodes) {
      const isFocused = focusedNodeId === node.id ? 1 : 0;
      const repoColor = getRepoColor(node.repo_name, repoOrder);
      const borderColor =
        focusedNodeId !== null ? getHopColor(node.depth) : '#1e2938';
      const borderWidth = focusedNodeId !== null ? (node.depth === 0 ? 4 : 2.8) : 1.5;

      elements.push({
        group: 'nodes',
        data: {
          id: node.id,
          label: node.normalized_route ? `${node.name}\n${node.normalized_route}` : node.name,
          nodeType: node.node_type,
          repoName: node.repo_name,
          shape: getCytoscapeShape(node.node_type),
          repoColor,
          borderColor,
          borderWidth,
          isFocused,
        },
      });
    }

    for (const edge of edges) {
      if (!nodeIds.has(edge.source_node_id) || !nodeIds.has(edge.target_node_id)) {
        continue;
      }
      const routeLabel =
        edge.is_cross_repo && typeof edge.metadata?.server_route === 'string'
          ? edge.metadata.server_route
          : '';
      elements.push({
        group: 'edges',
        data: {
          id: edge.id,
          source: edge.source_node_id,
          target: edge.target_node_id,
          edgeType: edge.edge_type,
          isCrossRepo: edge.is_cross_repo ? 1 : 0,
          routeLabel,
        },
      });
    }

    cy.elements().remove();
    cy.add(elements);

    if (elements.length > 0) {
      const layoutConfig =
        layoutMode === 'hierarchical'
          ? ({
              name: 'dagre',
              rankDir: 'LR',
              nodeSep: 42,
              rankSep: 95,
              edgeSep: 16,
              padding: 40,
              animate: false,
            } as unknown as cytoscape.LayoutOptions)
          : ({
              name: 'fcose',
              quality: 'default',
              randomize: true,
              animate: false,
              idealEdgeLength: 110,
              nodeRepulsion: 5500,
              padding: 40,
            } as unknown as cytoscape.LayoutOptions);

      cy.layout(layoutConfig).run();
      cy.fit(undefined, 42);
    }
  }, [nodes, edges, focusedNodeId, layoutMode, repoOrder]);

  // Sync visual selection ring without re-running layout
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.nodes().unselect();
    if (selectedNodeId) {
      cy.getElementById(selectedNodeId).select();
    }
  }, [selectedNodeId]);

  const handleFit = () => {
    cyRef.current?.fit(undefined, 42);
  };

  return (
    <main className="relative flex-1 min-w-0 bg-[#0b0f14] overflow-hidden">
      <div ref={containerRef} id="graph-canvas" className="w-full h-full" />

      {/* Top Overlay: Telemetry Pill + Floating Controls */}
      <div className="absolute top-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
        <div className="flex flex-wrap items-center gap-2 pointer-events-auto">
          <div className="px-3 py-1.5 rounded-md bg-[#111821]/95 backdrop-blur-sm border border-[#243040] text-xs flex items-center gap-3 shadow-lg">
            <span className="flex items-center gap-1.5 font-medium text-[#e6edf3]">
              {focusedNodeId ? (
                <>
                  <Crosshair className="w-3.5 h-3.5 text-amber-400" />
                  <span>Blast Radius</span>
                </>
              ) : (
                <>
                  <Network className="w-3.5 h-3.5 text-teal-400" />
                  <span>Architecture Overview</span>
                </>
              )}
            </span>
            {metrics && (
              <span className="flex items-center gap-2.5 text-[11px] font-mono text-[#8b9bb0]">
                <span>{metrics.total_nodes} nodes</span>
                <span>{metrics.total_edges} edges</span>
                <span className="text-amber-300">{metrics.cross_repo_edges} cross-repo</span>
                <span>{metrics.query_time_ms}ms</span>
              </span>
            )}
          </div>
          {loading && (
            <div className="px-2.5 py-1.5 rounded-md bg-[#111821]/95 border border-[#243040] text-[11px] font-mono text-teal-300">
              Querying graph...
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 pointer-events-auto">
          {/* Direction Toggle */}
          <div className="flex items-center rounded-md bg-[#111821]/95 border border-[#243040] p-0.5 shadow-lg">
            {(['upstream', 'both', 'downstream'] as BlastDirection[]).map((dir) => (
              <button
                key={dir}
                id={`direction-${dir}`}
                type="button"
                onClick={() => onDirectionChange(dir)}
                className={`px-2.5 py-1 rounded text-[11px] font-medium capitalize transition-colors cursor-pointer ${
                  direction === dir
                    ? 'bg-teal-600 text-white'
                    : 'text-[#8b9bb0] hover:text-[#e6edf3]'
                }`}
              >
                {dir}
              </button>
            ))}
          </div>

          {/* Hop Depth Slider */}
          <div className="flex items-center gap-2 px-3 py-1 rounded-md bg-[#111821]/95 border border-[#243040] shadow-lg">
            <span className="text-[11px] text-[#8b9bb0]">Depth</span>
            <input
              id="hop-depth-slider"
              type="range"
              min={1}
              max={6}
              value={depth}
              onChange={(e) => onDepthChange(Number(e.target.value))}
              className="w-20 accent-teal-500 cursor-pointer"
            />
            <span className="text-[11px] font-mono font-semibold text-teal-300 w-4 text-center">
              {depth}
            </span>
          </div>

          {/* Layout Switcher */}
          <div className="flex items-center rounded-md bg-[#111821]/95 border border-[#243040] p-0.5 shadow-lg">
            <button
              id="layout-hierarchical"
              type="button"
              onClick={() => onLayoutModeChange('hierarchical')}
              className={`px-2.5 py-1 rounded text-[11px] font-medium flex items-center gap-1 transition-colors cursor-pointer ${
                layoutMode === 'hierarchical'
                  ? 'bg-[#1c2836] text-[#e6edf3]'
                  : 'text-[#8b9bb0] hover:text-[#e6edf3]'
              }`}
            >
              <GitBranch className="w-3 h-3" />
              <span>Hierarchical</span>
            </button>
            <button
              id="layout-force"
              type="button"
              onClick={() => onLayoutModeChange('force')}
              className={`px-2.5 py-1 rounded text-[11px] font-medium transition-colors cursor-pointer ${
                layoutMode === 'force'
                  ? 'bg-[#1c2836] text-[#e6edf3]'
                  : 'text-[#8b9bb0] hover:text-[#e6edf3]'
              }`}
            >
              Force
            </button>
          </div>

          {/* Fit & Reset */}
          <div className="flex items-center gap-1">
            <button
              id="fit-to-screen-button"
              type="button"
              onClick={handleFit}
              title="Fit to screen"
              className="p-1.5 rounded-md bg-[#111821]/95 border border-[#243040] text-[#8b9bb0] hover:text-[#e6edf3] shadow-lg cursor-pointer"
            >
              <Maximize2 className="w-3.5 h-3.5" />
            </button>
            {focusedNodeId && (
              <button
                id="reset-overview-button"
                type="button"
                onClick={onResetOverview}
                title="Back to Architecture Overview"
                className="px-2.5 py-1.5 rounded-md bg-[#111821]/95 border border-[#243040] text-[11px] text-[#8b9bb0] hover:text-[#e6edf3] flex items-center gap-1 shadow-lg cursor-pointer"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Overview</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Empty Canvas State */}
      {!loading && nodes.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="max-w-sm text-center px-6 py-5 rounded-lg bg-[#111821]/90 border border-[#243040]">
            <p className="text-sm font-medium text-[#e6edf3]">No Graph Nodes Loaded</p>
            <p className="mt-1.5 text-xs text-[#7c8fa6]">
              Register repositories using the top-right button or wait for indexing to complete.
            </p>
          </div>
        </div>
      )}

      {/* Bottom-Left Compact Legend */}
      <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-md bg-[#111821]/90 border border-[#243040] text-[10px] font-mono text-[#8b9bb0] flex flex-wrap items-center gap-3 pointer-events-none">
        <span>⬡ API Route</span>
        <span>▢ UI Component</span>
        <span>● Function</span>
        <span>⯃ Class</span>
        <span className="text-amber-300">- - Cross-Repo CALLS_API</span>
        {focusedNodeId && (
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#fbbf24]" /> Target
            <span className="w-2 h-2 rounded-full bg-[#f43f5e] ml-1" /> Hop 1
            <span className="w-2 h-2 rounded-full bg-[#fb923c] ml-1" /> Hop 2
            <span className="w-2 h-2 rounded-full bg-[#38bdf8] ml-1" /> Hop 3+
          </span>
        )}
      </div>
    </main>
  );
}
