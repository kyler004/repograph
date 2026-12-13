import type { BlastDirection, EdgeType, NodeType, RiskLevel } from '../../types/api';

export interface DemoCodeSpan {
  text: string;
  tone?: 'default' | 'keyword' | 'string' | 'route' | 'type' | 'comment';
}

export interface DemoCodeLine {
  lineNumber: number;
  highlight?: boolean;
  spans: DemoCodeSpan[];
}

export interface DemoImpactBrief {
  riskLevel: RiskLevel;
  sourceMode: string;
  summary: string;
  affectedRepos: string[];
  checklist: string[];
}

export interface DemoNode {
  id: string;
  repoName: 'web-portal' | 'billing-api';
  nodeType: NodeType;
  name: string;
  qualifiedName: string;
  filePath: string;
  language: 'python' | 'typescript' | 'tsx';
  startLine: number;
  endLine: number;
  normalizedRoute?: string;
  isOrphan?: boolean;
  x: number;
  y: number;
  codeLines: DemoCodeLine[];
  impactBrief: DemoImpactBrief;
}

export interface DemoEdge {
  id: string;
  sourceId: string;
  targetId: string;
  edgeType: EdgeType;
  isCrossRepo: boolean;
  label?: string;
}

export interface DemoBlastResult {
  hopByNode: Record<string, number>;
  activeEdgeIds: Set<string>;
  impactedRepos: string[];
  crossRepoBridges: number;
  totalImpacted: number;
  queryMs: number;
}

export const DEMO_REPOS = [
  {
    name: 'web-portal' as const,
    stack: 'TypeScript / React',
    color: '#4C51DE',
    badgeVariant: 'cobalt' as const,
  },
  {
    name: 'billing-api' as const,
    stack: 'Python / FastAPI',
    color: '#389440',
    badgeVariant: 'signal' as const,
  },
];

export const DEMO_NODE_WIDTH = 180;
export const DEMO_NODE_HEIGHT = 58;

export const DEMO_NODES: DemoNode[] = [
  {
    id: 'invoice_list',
    repoName: 'web-portal',
    nodeType: 'component',
    name: 'InvoiceList',
    qualifiedName: 'web-portal:src/components/InvoiceList.tsx:InvoiceList',
    filePath: 'src/components/InvoiceList.tsx',
    language: 'tsx',
    startLine: 6,
    endLine: 24,
    x: 18,
    y: 28,
    codeLines: [
      {
        lineNumber: 6,
        highlight: true,
        spans: [
          { text: 'export function ', tone: 'keyword' },
          { text: 'InvoiceList', tone: 'type' },
          { text: '() {' },
        ],
      },
      {
        lineNumber: 7,
        highlight: true,
        spans: [
          { text: '  const ', tone: 'keyword' },
          { text: '{ invoices, settleInvoice } = ' },
          { text: 'useInvoices', tone: 'route' },
          { text: '();' },
        ],
      },
      {
        lineNumber: 12,
        spans: [
          { text: '  <button onClick={() => ' },
          { text: 'submitNewInvoice', tone: 'route' },
          { text: '(' },
          { text: "'cust_1'", tone: 'string' },
          { text: ', 2500)}>' },
        ],
      },
      {
        lineNumber: 17,
        highlight: true,
        spans: [
          { text: '    <button onClick={() => ' },
          { text: 'settleInvoice', tone: 'route' },
          { text: '(inv.id, token)}>Pay</button>' },
        ],
      },
      {
        lineNumber: 18,
        spans: [
          { text: '    <' },
          { text: 'InvoiceDetail', tone: 'type' },
          { text: ' invoiceId={inv.id} customerId={inv.customer_id} />' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'Low',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Root UI component rendering invoice rows and dispatching settleInvoice / InvoiceDetail actions. Changes remain contained inside web-portal unless payload props shift.',
      affectedRepos: ['web-portal', 'billing-api'],
      checklist: [
        'Verify settleInvoice callback signature matches useInvoices hook return contract.',
        'Confirm InvoiceDetail receives customerId string prop without undefined fallback.',
        'Run frontend component tests against mocked /api/v1/invoices responses.',
      ],
    },
  },
  {
    id: 'invoice_detail',
    repoName: 'web-portal',
    nodeType: 'component',
    name: 'InvoiceDetail',
    qualifiedName: 'web-portal:src/components/InvoiceDetail.tsx:InvoiceDetail',
    filePath: 'src/components/InvoiceDetail.tsx',
    language: 'tsx',
    startLine: 10,
    endLine: 22,
    x: 18,
    y: 226,
    codeLines: [
      {
        lineNumber: 10,
        highlight: true,
        spans: [
          { text: 'export const ', tone: 'keyword' },
          { text: 'InvoiceDetail', tone: 'type' },
          { text: ': React.FC<InvoiceDetailProps> = ({ invoiceId }) => {' },
        ],
      },
      {
        lineNumber: 11,
        spans: [
          { text: '  const ', tone: 'keyword' },
          { text: 'handleInspect = ' },
          { text: 'async', tone: 'keyword' },
          { text: ' () => {' },
        ],
      },
      {
        lineNumber: 12,
        highlight: true,
        spans: [
          { text: '    await ', tone: 'keyword' },
          { text: 'fetchInvoiceById', tone: 'route' },
          { text: '(invoiceId);' },
        ],
      },
      {
        lineNumber: 13,
        spans: [
          { text: '    await ', tone: 'keyword' },
          { text: 'fetchCustomer', tone: 'route' },
          { text: '(customerId);' },
        ],
      },
      { lineNumber: 14, spans: [{ text: '  };' }] },
    ],
    impactBrief: {
      riskLevel: 'Low',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Leaf detail component invoked by InvoiceList. Downstream traversal reaches billing-api GET /invoices/:param through fetchInvoiceById.',
      affectedRepos: ['web-portal', 'billing-api'],
      checklist: [
        'Ensure invoiceId prop validation handles empty or missing IDs before fetch.',
        'Check GET /invoices/:param response DTO fields stay compatible with detail view.',
        'Add loading error boundary around handleInspect async request.',
      ],
    },
  },
  {
    id: 'use_invoices',
    repoName: 'web-portal',
    nodeType: 'function',
    name: 'useInvoices',
    qualifiedName: 'web-portal:src/hooks/useInvoices.ts:useInvoices',
    filePath: 'src/hooks/useInvoices.ts',
    language: 'typescript',
    startLine: 9,
    endLine: 31,
    x: 224,
    y: 28,
    codeLines: [
      {
        lineNumber: 9,
        highlight: true,
        spans: [
          { text: 'export function ', tone: 'keyword' },
          { text: 'useInvoices', tone: 'route' },
          { text: '() {' },
        ],
      },
      {
        lineNumber: 26,
        highlight: true,
        spans: [
          { text: '  async function ', tone: 'keyword' },
          { text: 'settleInvoice', tone: 'type' },
          { text: '(invoiceId: ', tone: 'default' },
          { text: 'string', tone: 'type' },
          { text: ', token: ', tone: 'default' },
          { text: 'string', tone: 'type' },
          { text: ') {' },
        ],
      },
      {
        lineNumber: 27,
        highlight: true,
        spans: [
          { text: '    await ', tone: 'keyword' },
          { text: 'payInvoice', tone: 'route' },
          { text: '(invoiceId, token);' },
        ],
      },
      { lineNumber: 28, spans: [{ text: '  }' }] },
      {
        lineNumber: 30,
        spans: [
          { text: '  return ', tone: 'keyword' },
          { text: '{ invoices, loading, submitNewInvoice, settleInvoice };' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'Medium',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'React state hook coordinating invoice creation and payment settlement. Upstream breaks InvoiceList; downstream crosses into billing-api payment routes.',
      affectedRepos: ['web-portal', 'billing-api'],
      checklist: [
        'Preserve settleInvoice(invoiceId, token) parameter order for InvoiceList callers.',
        'Coordinate request body changes with payInvoice in src/api/client.ts.',
        'Verify optimistic state refresh after POST /invoices/:param/pay succeeds.',
      ],
    },
  },
  {
    id: 'pay_invoice_client',
    repoName: 'web-portal',
    nodeType: 'function',
    name: 'payInvoice',
    qualifiedName: 'web-portal:src/api/client.ts:payInvoice',
    filePath: 'src/api/client.ts',
    language: 'typescript',
    startLine: 32,
    endLine: 34,
    x: 224,
    y: 126,
    codeLines: [
      {
        lineNumber: 32,
        highlight: true,
        spans: [
          { text: 'export async function ', tone: 'keyword' },
          { text: 'payInvoice', tone: 'route' },
          { text: '(invoiceId: ', tone: 'default' },
          { text: 'string', tone: 'type' },
          { text: ', paymentToken: ', tone: 'default' },
          { text: 'string', tone: 'type' },
          { text: '): ', tone: 'default' },
          { text: 'Promise<void>', tone: 'type' },
          { text: ' {' },
        ],
      },
      {
        lineNumber: 33,
        highlight: true,
        spans: [
          { text: '  await ', tone: 'keyword' },
          { text: 'apiClient.post(' },
          { text: '`/invoices/${invoiceId}/pay`', tone: 'string' },
          { text: ', { payment_token: paymentToken });' },
        ],
      },
      { lineNumber: 34, spans: [{ text: '}' }] },
    ],
    impactBrief: {
      riskLevel: 'High',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Cross-repo HTTP bridge client. Stitched via CALLS_API to FastAPI pay_invoice handler; payload or path mutations break billing-api contract compatibility.',
      affectedRepos: ['web-portal', 'billing-api'],
      checklist: [
        'Keep normalized URL path /invoices/${invoiceId}/pay aligned with @router.post("/{invoice_id}/pay").',
        'Ensure payment_token field name matches FastAPI query/body validation.',
        'Update settleInvoice in useInvoices.ts if payInvoice adds new required arguments.',
      ],
    },
  },
  {
    id: 'fetch_invoice_client',
    repoName: 'web-portal',
    nodeType: 'function',
    name: 'fetchInvoiceById',
    qualifiedName: 'web-portal:src/api/client.ts:fetchInvoiceById',
    filePath: 'src/api/client.ts',
    language: 'typescript',
    startLine: 27,
    endLine: 30,
    x: 224,
    y: 226,
    codeLines: [
      {
        lineNumber: 27,
        highlight: true,
        spans: [
          { text: 'export async function ', tone: 'keyword' },
          { text: 'fetchInvoiceById', tone: 'route' },
          { text: '(invoiceId: ', tone: 'default' },
          { text: 'string', tone: 'type' },
          { text: '): ', tone: 'default' },
          { text: 'Promise<InvoiceDTO>', tone: 'type' },
          { text: ' {' },
        ],
      },
      {
        lineNumber: 28,
        highlight: true,
        spans: [
          { text: '  const ', tone: 'keyword' },
          { text: 'res = ' },
          { text: 'await ', tone: 'keyword' },
          { text: 'apiClient.get<InvoiceDTO>(' },
          { text: '`/invoices/${invoiceId}`', tone: 'string' },
          { text: ');' },
        ],
      },
      {
        lineNumber: 29,
        spans: [
          { text: '  return ', tone: 'keyword' },
          { text: 'res.data;' },
        ],
      },
      { lineNumber: 30, spans: [{ text: '}' }] },
    ],
    impactBrief: {
      riskLevel: 'Medium',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Typed axios client bridged to billing-api GET /invoices/:param. InvoiceDTO shape changes propagate directly to InvoiceDetail.',
      affectedRepos: ['web-portal', 'billing-api'],
      checklist: [
        'Verify InvoiceDTO interface matches FastAPI get_invoice return dict.',
        'Check InvoiceDetail handleInspect consumer for any renamed DTO keys.',
        'Confirm dynamic path normalization resolves /invoices/:param.',
      ],
    },
  },
  {
    id: 'route_pay',
    repoName: 'billing-api',
    nodeType: 'api_endpoint',
    name: 'pay_invoice',
    qualifiedName: 'billing-api:app/routes/invoices.py:pay_invoice',
    filePath: 'app/routes/invoices.py',
    language: 'python',
    startLine: 29,
    endLine: 31,
    normalizedRoute: 'POST /invoices/:param/pay',
    x: 576,
    y: 100,
    codeLines: [
      {
        lineNumber: 29,
        highlight: true,
        spans: [
          { text: '@router.post(', tone: 'route' },
          { text: '"/{invoice_id}/pay"', tone: 'string' },
          { text: ')', tone: 'route' },
        ],
      },
      {
        lineNumber: 30,
        highlight: true,
        spans: [
          { text: 'def ', tone: 'keyword' },
          { text: 'pay_invoice', tone: 'type' },
          { text: '(invoice_id: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ', payment_token: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ') -> ', tone: 'default' },
          { text: 'dict', tone: 'type' },
          { text: ':' },
        ],
      },
      {
        lineNumber: 31,
        highlight: true,
        spans: [
          { text: '    return ', tone: 'keyword' },
          { text: 'process_invoice_payment', tone: 'route' },
          { text: '(invoice_id=invoice_id, payment_token=payment_token)' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'Critical',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Public FastAPI endpoint stitched directly to web-portal payInvoice via CALLS_API. Changing path, HTTP method, or required fields breaks production checkouts.',
      affectedRepos: ['billing-api', 'web-portal'],
      checklist: [
        'Deploy backward-compatible optional parameter defaults before updating web-portal.',
        'Coordinate schema update with payInvoice (src/api/client.ts:32).',
        'Verify settleInvoice and InvoiceList UI triggers post-deployment.',
      ],
    },
  },
  {
    id: 'route_get',
    repoName: 'billing-api',
    nodeType: 'api_endpoint',
    name: 'get_invoice',
    qualifiedName: 'billing-api:app/routes/invoices.py:get_invoice',
    filePath: 'app/routes/invoices.py',
    language: 'python',
    startLine: 24,
    endLine: 26,
    normalizedRoute: 'GET /invoices/:param',
    x: 576,
    y: 208,
    codeLines: [
      {
        lineNumber: 24,
        highlight: true,
        spans: [
          { text: '@router.get(', tone: 'route' },
          { text: '"/{invoice_id}"', tone: 'string' },
          { text: ')', tone: 'route' },
        ],
      },
      {
        lineNumber: 25,
        highlight: true,
        spans: [
          { text: 'def ', tone: 'keyword' },
          { text: 'get_invoice', tone: 'type' },
          { text: '(invoice_id: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ') -> ', tone: 'default' },
          { text: 'dict', tone: 'type' },
          { text: ':' },
        ],
      },
      {
        lineNumber: 26,
        spans: [
          { text: '    return ', tone: 'keyword' },
          { text: 'get_invoice_by_id', tone: 'route' },
          { text: '(invoice_id=invoice_id)' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'Medium',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Cross-repo read contract consumed by web-portal fetchInvoiceById and InvoiceDetail. Response field removals will cause runtime undefined reads in React.',
      affectedRepos: ['billing-api', 'web-portal'],
      checklist: [
        'Validate InvoiceDTO fields in web-portal/src/api/client.ts stay populated.',
        'Keep /{invoice_id} path parameter normalized to GET /invoices/:param.',
        'Verify 404/missing invoice handling in InvoiceDetail.',
      ],
    },
  },
  {
    id: 'route_archive_orphan',
    repoName: 'billing-api',
    nodeType: 'api_endpoint',
    name: 'archive_invoice_legacy',
    qualifiedName: 'billing-api:app/routes/invoices.py:archive_invoice_legacy',
    filePath: 'app/routes/invoices.py',
    language: 'python',
    startLine: 34,
    endLine: 36,
    normalizedRoute: 'DELETE /invoices/:param/archive',
    isOrphan: true,
    x: 576,
    y: 310,
    codeLines: [
      {
        lineNumber: 34,
        highlight: true,
        spans: [
          { text: '@router.delete(', tone: 'route' },
          { text: '"/{invoice_id}/archive"', tone: 'string' },
          { text: ')', tone: 'route' },
        ],
      },
      {
        lineNumber: 35,
        highlight: true,
        spans: [
          { text: 'def ', tone: 'keyword' },
          { text: 'archive_invoice_legacy', tone: 'type' },
          { text: '(invoice_id: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ') -> ', tone: 'default' },
          { text: 'dict', tone: 'type' },
          { text: ':' },
        ],
      },
      {
        lineNumber: 36,
        spans: [
          { text: '    return ', tone: 'keyword' },
          { text: '{"archived": invoice_id}' },
        ],
      },
      {
        lineNumber: 37,
        spans: [
          { text: '# 0 incoming CALLS_API edges across indexed repositories', tone: 'comment' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'Low',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Orphaned backend route with 0 incoming CALLS_API edges across web-portal and 0 downstream service calls. Safe candidate for deprecation after external webhook audit.',
      affectedRepos: ['billing-api'],
      checklist: [
        'Confirm no external cron or third-party webhooks hit DELETE /invoices/:param/archive.',
        'Add deprecation warning header before deleting route handler.',
        'Remove legacy route fixture once access logs confirm zero traffic.',
      ],
    },
  },
  {
    id: 'process_payment',
    repoName: 'billing-api',
    nodeType: 'function',
    name: 'process_invoice_payment',
    qualifiedName: 'billing-api:app/services/billing_service.py:process_invoice_payment',
    filePath: 'app/services/billing_service.py',
    language: 'python',
    startLine: 36,
    endLine: 42,
    x: 782,
    y: 100,
    codeLines: [
      {
        lineNumber: 36,
        highlight: true,
        spans: [
          { text: 'def ', tone: 'keyword' },
          { text: 'process_invoice_payment', tone: 'type' },
          { text: '(invoice_id: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ', payment_token: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ') -> ', tone: 'default' },
          { text: 'dict', tone: 'type' },
          { text: ':' },
        ],
      },
      {
        lineNumber: 37,
        spans: [{ text: '    inv = _INVOICE_STORE.get(invoice_id)' }],
      },
      {
        lineNumber: 38,
        spans: [{ text: '    amount = inv.total_cents if inv else 1000' }],
      },
      {
        lineNumber: 39,
        highlight: true,
        spans: [
          { text: '    receipt = ' },
          { text: 'charge_card', tone: 'route' },
          { text: '(amount_cents=amount, payment_token=payment_token)' },
        ],
      },
      {
        lineNumber: 40,
        spans: [
          { text: '    if ', tone: 'keyword' },
          { text: 'inv is not None:' },
        ],
      },
      {
        lineNumber: 41,
        spans: [{ text: '        inv.mark_paid()' }],
      },
      {
        lineNumber: 42,
        spans: [
          { text: '    return ', tone: 'keyword' },
          { text: '{"invoice_id": invoice_id, "receipt": receipt}' },
        ],
      },
    ],
    impactBrief: {
      riskLevel: 'High',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Modifying process_invoice_payment propagates 1 hop upstream to FastAPI pay_invoice, crosses the CALLS_API bridge into web-portal payInvoice, and reaches InvoiceList.',
      affectedRepos: ['billing-api', 'web-portal'],
      checklist: [
        'Keep invoice_id & payment_token backward-compatible in pay_invoice route.',
        'Update web-portal payInvoice (src/api/client.ts:32) if request contract changes.',
        'Verify charge_card amount_cents > 0 guard before settling invoice state.',
      ],
    },
  },
  {
    id: 'charge_card',
    repoName: 'billing-api',
    nodeType: 'function',
    name: 'charge_card',
    qualifiedName: 'billing-api:app/services/payment_gateway.py:charge_card',
    filePath: 'app/services/payment_gateway.py',
    language: 'python',
    startLine: 1,
    endLine: 8,
    x: 782,
    y: 220,
    codeLines: [
      {
        lineNumber: 1,
        highlight: true,
        spans: [
          { text: 'def ', tone: 'keyword' },
          { text: 'charge_card', tone: 'type' },
          { text: '(amount_cents: ', tone: 'default' },
          { text: 'int', tone: 'type' },
          { text: ', payment_token: ', tone: 'default' },
          { text: 'str', tone: 'type' },
          { text: ') -> ', tone: 'default' },
          { text: 'dict', tone: 'type' },
          { text: ':' },
        ],
      },
      {
        lineNumber: 2,
        highlight: true,
        spans: [
          { text: '    if ', tone: 'keyword' },
          { text: 'amount_cents <= 0:' },
        ],
      },
      {
        lineNumber: 3,
        spans: [
          { text: '        raise ', tone: 'keyword' },
          { text: 'ValueError(', tone: 'default' },
          { text: '"Charge amount must be positive"', tone: 'string' },
          { text: ')' },
        ],
      },
      {
        lineNumber: 4,
        spans: [
          { text: '    return ', tone: 'keyword' },
          { text: '{' },
        ],
      },
      {
        lineNumber: 5,
        spans: [
          { text: '        ' },
          { text: '"charged_cents"', tone: 'string' },
          { text: ': amount_cents, ' },
          { text: '"status"', tone: 'string' },
          { text: ': ' },
          { text: '"settled"', tone: 'string' },
        ],
      },
      { lineNumber: 8, spans: [{ text: '    }' }] },
    ],
    impactBrief: {
      riskLevel: 'Critical',
      sourceMode: 'gemini-2.5-flash',
      summary:
        'Core payment settlement leaf function. A signature or exception change ripples 3 hops upstream across billing-api routes and into web-portal checkout UI.',
      affectedRepos: ['billing-api', 'web-portal'],
      checklist: [
        'Handle ValueError explicitly in process_invoice_payment before returning HTTP 500.',
        'Confirm receipt dict keys remain stable for POST /invoices/:param/pay.',
        'Re-test settleInvoice error states in web-portal InvoiceList.',
      ],
    },
  },
];

export const DEMO_EDGES: DemoEdge[] = [
  {
    id: 'e_list_use',
    sourceId: 'invoice_list',
    targetId: 'use_invoices',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
  {
    id: 'e_list_detail',
    sourceId: 'invoice_list',
    targetId: 'invoice_detail',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
  {
    id: 'e_use_pay',
    sourceId: 'use_invoices',
    targetId: 'pay_invoice_client',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
  {
    id: 'e_detail_fetch',
    sourceId: 'invoice_detail',
    targetId: 'fetch_invoice_client',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
  {
    id: 'e_api_pay',
    sourceId: 'pay_invoice_client',
    targetId: 'route_pay',
    edgeType: 'CALLS_API',
    isCrossRepo: true,
    label: 'POST /invoices/:param/pay',
  },
  {
    id: 'e_api_get',
    sourceId: 'fetch_invoice_client',
    targetId: 'route_get',
    edgeType: 'CALLS_API',
    isCrossRepo: true,
    label: 'GET /invoices/:param',
  },
  {
    id: 'e_route_process',
    sourceId: 'route_pay',
    targetId: 'process_payment',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
  {
    id: 'e_process_charge',
    sourceId: 'process_payment',
    targetId: 'charge_card',
    edgeType: 'CALLS',
    isCrossRepo: false,
  },
];

export const DEMO_NODE_MAP: Record<string, DemoNode> = Object.fromEntries(
  DEMO_NODES.map((node) => [node.id, node])
);

export function computeDemoBlastRadius(
  targetId: string,
  direction: BlastDirection,
  maxDepth: number
): DemoBlastResult {
  const hopByNode: Record<string, number> = { [targetId]: 0 };
  const activeEdgeIds = new Set<string>();

  const traverse = (dir: 'upstream' | 'downstream') => {
    const visited = new Set<string>([targetId]);
    const queue: Array<{ id: string; depth: number }> = [{ id: targetId, depth: 0 }];

    while (queue.length > 0) {
      const current = queue.shift()!;
      if (current.depth >= maxDepth) continue;

      for (const edge of DEMO_EDGES) {
        const nextId =
          dir === 'upstream'
            ? edge.targetId === current.id
              ? edge.sourceId
              : null
            : edge.sourceId === current.id
            ? edge.targetId
            : null;

        if (!nextId) continue;

        activeEdgeIds.add(edge.id);
        const nextDepth = current.depth + 1;
        if (hopByNode[nextId] === undefined || nextDepth < hopByNode[nextId]) {
          hopByNode[nextId] = nextDepth;
        }

        if (!visited.has(nextId)) {
          visited.add(nextId);
          queue.push({ id: nextId, depth: nextDepth });
        }
      }
    }
  };

  if (direction === 'upstream' || direction === 'both') {
    traverse('upstream');
  }
  if (direction === 'downstream' || direction === 'both') {
    traverse('downstream');
  }

  const impactedIds = Object.keys(hopByNode);
  const impactedRepos = Array.from(
    new Set(impactedIds.map((id) => DEMO_NODE_MAP[id]?.repoName).filter(Boolean))
  );
  const crossRepoBridges = DEMO_EDGES.filter(
    (e) => e.isCrossRepo && activeEdgeIds.has(e.id)
  ).length;

  // Deterministic, realistic CTE latency telemetry derived from hop count & graph size
  const queryMs = Math.min(44, 6 + impactedIds.length * 2 + maxDepth * 3);

  return {
    hopByNode,
    activeEdgeIds,
    impactedRepos,
    crossRepoBridges,
    totalImpacted: impactedIds.length,
    queryMs,
  };
}
