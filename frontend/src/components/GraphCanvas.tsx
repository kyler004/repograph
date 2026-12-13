import { useEffect, useRef } from 'react';
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape';
import dagre from 'cytoscape-dagre';
import fcose from 'cytoscape-fcose';
import {
  RiExpandDiagonalLine,
  RiFocus3Fill,
  RiGitBranchLine,
  RiNodeTree,
  RiRestartLine,
  RiShareLine,
} from '@remixicon/react';
import type {
  BlastDirection,
  BlastRadiusMetrics,
  GraphEdgeItem,
  GraphNodeItem,
  LayoutMode,
  NodeType,
} from '../types/api';
import { BLAST_HOP_TOKENS } from '../styles/designTokens';
import { CYTOSCAPE_THEME, getHopColor, getRepoColor } from '../utils/graphTheme';
import { Button, SegmentedControl } from './ui';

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

function truncateLabel(value: string, maxLen: number): string {
  return value.length > maxLen ? `${value.slice(0, maxLen - 1)}…` : value;
}

function formatNodeLabel(node: GraphNodeItem): string {
  if (node.normalized_route) {
    return `${truncateLabel(node.name, 24)}\n${truncateLabel(node.normalized_route, 26)}`;
  }
  return truncateLabel(node.name, 26);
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
            color: CYTOSCAPE_THEME.labelColor,
            'font-size': 11,
            'font-family': CYTOSCAPE_THEME.fontSans,
            'font-weight': 500,
            'text-valign': 'bottom',
            'text-margin-y': 7,
            'text-background-color': CYTOSCAPE_THEME.labelBg,
            'text-background-opacity': 0.9,
            'text-background-padding': '3px',
            'text-max-width': '155px',
            'text-wrap': 'wrap',
            'line-height': 1.25 as never,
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
            'border-color': CYTOSCAPE_THEME.selectedBorder,
            'border-width': 3.5,
            'overlay-color': CYTOSCAPE_THEME.selectedOverlay,
            'overlay-opacity': 0.12,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.5,
            'line-color': CYTOSCAPE_THEME.edgeDefault,
            'target-arrow-color': CYTOSCAPE_THEME.edgeDefaultArrow,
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
            'line-color': CYTOSCAPE_THEME.edgeImports,
            'target-arrow-color': CYTOSCAPE_THEME.edgeImportsArrow,
          },
        },
        {
          selector: 'edge[edgeType = "INHERITS"]',
          style: {
            width: 1.8,
            'line-color': CYTOSCAPE_THEME.edgeInherits,
            'target-arrow-color': CYTOSCAPE_THEME.edgeInherits,
            'target-arrow-fill': 'hollow',
          },
        },
        {
          selector: 'edge[isCrossRepo = 1]',
          style: {
            width: 2.2,
            'line-style': 'dashed',
            'line-dash-pattern': [7, 4],
            'line-dash-offset': 0,
            'line-color': CYTOSCAPE_THEME.edgeCrossRepo,
            'target-arrow-color': CYTOSCAPE_THEME.edgeCrossRepo,
            label: 'data(routeLabel)',
            color: CYTOSCAPE_THEME.edgeCrossRepoText,
            'font-size': 9,
            'font-family': CYTOSCAPE_THEME.fontMono,
            'text-background-color': CYTOSCAPE_THEME.edgeCrossRepoPillBg,
            'text-background-opacity': 0.95,
            'text-background-padding': '3px',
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

    // Subtle animated dash offset for cross-repo edges (pause when hidden or dense)
    let offset = 0;
    let intervalId: number | null = null;

    const startTicker = () => {
      if (intervalId !== null || document.hidden) return;
      intervalId = window.setInterval(() => {
        if (!cyRef.current || document.hidden) return;
        const crossEdges = cyRef.current.edges('[isCrossRepo = 1]');
        if (crossEdges.length > 0 && crossEdges.length <= 50) {
          offset = (offset - 1) % 22;
          crossEdges.style('line-dash-offset', offset);
        }
      }, 90);
    };

    const stopTicker = () => {
      if (intervalId !== null) {
        window.clearInterval(intervalId);
        intervalId = null;
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        stopTicker();
      } else {
        startTicker();
      }
    };

    startTicker();
    document.addEventListener('visibilitychange', handleVisibilityChange);

    return () => {
      stopTicker();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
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
        focusedNodeId !== null ? getHopColor(node.depth) : CYTOSCAPE_THEME.defaultBorder;
      const borderWidth = focusedNodeId !== null ? (node.depth === 0 ? 3.5 : 2.6) : 1.5;

      elements.push({
        group: 'nodes',
        data: {
          id: node.id,
          label: formatNodeLabel(node),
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
              nodeSep: 46,
              rankSep: 105,
              edgeSep: 18,
              padding: 40,
              animate: false,
            } as unknown as cytoscape.LayoutOptions)
          : ({
              name: 'fcose',
              quality: 'default',
              randomize: true,
              animate: false,
              idealEdgeLength: 115,
              nodeRepulsion: 5800,
              padding: 40,
            } as unknown as cytoscape.LayoutOptions);

      cy.layout(layoutConfig).run();
      cy.fit(undefined, 44);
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
    cyRef.current?.fit(undefined, 44);
  };

  return (
    <main className="relative flex-1 min-w-0 bg-canvas overflow-hidden">
      <div ref={containerRef} id="graph-canvas" className="w-full h-full" />

      {/* Top Overlay: Telemetry Pill + Floating Controls */}
      <div className="absolute top-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
        <div className="flex flex-wrap items-center gap-2 pointer-events-auto">
          <div className="px-3 py-1.5 rounded-[var(--radius-sm)] bg-surface/92 backdrop-blur-md border border-border-subtle text-xs flex items-center gap-3 shadow-[var(--shadow-panel)]">
            <span className="flex items-center gap-1.5 font-semibold text-ink-primary">
              {focusedNodeId ? (
                <>
                  <RiFocus3Fill className="w-3.5 h-3.5 text-bridge-400" />
                  <span>Blast Radius</span>
                </>
              ) : (
                <>
                  <RiNodeTree className="w-3.5 h-3.5 text-signal-400" />
                  <span>Architecture Overview</span>
                </>
              )}
            </span>
            {metrics && (
              <span className="flex items-center gap-2.5 text-[11px] font-mono tabular-nums text-ink-muted">
                <span>{metrics.total_nodes} nodes</span>
                <span>{metrics.total_edges} edges</span>
                <span className="text-bridge-300">{metrics.cross_repo_edges} cross-repo</span>
                <span>{metrics.query_time_ms}ms</span>
              </span>
            )}
          </div>
          {loading && (
            <div className="px-2.5 py-1.5 rounded-[var(--radius-sm)] bg-surface/92 border border-border-subtle text-[11px] font-mono text-cobalt-200">
              Querying graph...
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 pointer-events-auto">
          <SegmentedControl
            tone="navy"
            value={direction}
            onChange={onDirectionChange}
            className="bg-shell/95 backdrop-blur-md border-border-subtle shadow-[var(--shadow-panel)]"
            options={[
              { buttonId: 'direction-upstream', value: 'upstream', label: 'Upstream' },
              { buttonId: 'direction-both', value: 'both', label: 'Both' },
              { buttonId: 'direction-downstream', value: 'downstream', label: 'Downstream' },
            ]}
          />

          <div className="flex items-center gap-2.5 px-3 py-1.5 rounded-[var(--radius-sm)] bg-surface/92 backdrop-blur-md border border-border-subtle shadow-[var(--shadow-panel)]">
            <span className="text-[11px] font-medium text-ink-muted">Depth</span>
            <input
              id="hop-depth-slider"
              type="range"
              min={1}
              max={6}
              value={depth}
              onChange={(e) => onDepthChange(Number(e.target.value))}
              className="rg-slider w-20"
            />
            <span className="text-[11px] font-mono font-semibold tabular-nums text-ink-primary w-4 text-center">
              {depth}
            </span>
          </div>

          <SegmentedControl
            tone="cobalt"
            value={layoutMode}
            onChange={onLayoutModeChange}
            className="bg-shell/95 backdrop-blur-md border-border-subtle shadow-[var(--shadow-panel)]"
            options={[
              {
                buttonId: 'layout-hierarchical',
                value: 'hierarchical',
                label: 'Hierarchical',
                icon: <RiGitBranchLine className="w-3.5 h-3.5" />,
              },
              {
                buttonId: 'layout-force',
                value: 'force',
                label: 'Force',
                icon: <RiShareLine className="w-3.5 h-3.5" />,
              },
            ]}
          />

          <div className="flex items-center gap-1.5">
            <Button
              id="fit-to-screen-button"
              size="icon"
              variant="secondary"
              onClick={handleFit}
              title="Fit to screen"
              aria-label="Fit to screen"
              className="shadow-[var(--shadow-panel)]"
            >
              <RiExpandDiagonalLine className="w-3.5 h-3.5" />
            </Button>
            {focusedNodeId && (
              <Button
                id="reset-overview-button"
                size="sm"
                variant="secondary"
                onClick={onResetOverview}
                title="Back to Architecture Overview"
                leadingIcon={<RiRestartLine className="w-3.5 h-3.5" />}
                className="shadow-[var(--shadow-panel)]"
              >
                Overview
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Empty Canvas State */}
      {!loading && nodes.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
          <div className="max-w-sm text-center px-6 py-5 rounded-[var(--radius-md)] bg-surface-subtle/95 border border-border-subtle shadow-[var(--shadow-panel)]">
            <p className="text-sm font-semibold text-ink-primary">No Graph Nodes Loaded</p>
            <p className="mt-1.5 text-xs text-ink-muted leading-relaxed">
              Register repositories using the top-right button or wait for indexing to complete.
            </p>
          </div>
        </div>
      )}

      {/* Bottom-Left Compact Legend */}
      <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-[var(--radius-sm)] bg-shell/92 backdrop-blur-sm border border-border-hairline text-[10px] font-mono text-ink-muted flex flex-wrap items-center gap-3 pointer-events-none">
        <span>⬡ API Route</span>
        <span>▢ UI Component</span>
        <span>● Function</span>
        <span>⯃ Class</span>
        <span className="text-bridge-300">- - Cross-Repo CALLS_API</span>
        {focusedNodeId && (
          <span className="flex items-center gap-2 pl-2 border-l border-border-hairline">
            {BLAST_HOP_TOKENS.slice(0, 4).map((hop) => (
              <span key={hop.hop} className="inline-flex items-center gap-1">
                <span
                  className="w-2 h-2 rounded-full"
                  style={{ backgroundColor: hop.hex }}
                />
                <span>{hop.hop === 'Target (0)' ? 'Target' : hop.hop}</span>
              </span>
            ))}
          </span>
        )}
      </div>
    </main>
  );
}
