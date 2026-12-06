from pathlib import Path

from app.indexer.typescript_parser import parse_typescript_file

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "web_portal"


def test_typescript_parser_extracts_axios_create_and_fetch_http_calls() -> None:
    client_bytes = (FIXTURES / "src" / "api" / "client.ts").read_bytes()
    res = parse_typescript_file("web-portal", "src/api/client.ts", client_bytes, "sha_ts1")

    http_calls = {
        (r.source_qualified_name.split(":")[-1], r.normalized_route)
        for r in res.references
        if r.ref_type == "HTTP_CALL"
    }
    assert ("fetchInvoices", "GET /api/v1/invoices") in http_calls
    assert ("createInvoice", "POST /api/v1/invoices") in http_calls
    assert ("fetchInvoiceById", "GET /api/v1/invoices/:param") in http_calls
    assert ("payInvoice", "POST /api/v1/invoices/:param/pay") in http_calls
    assert ("fetchCustomer", "GET /api/v1/customers/:param") in http_calls


def test_typescript_parser_extracts_react_components_jsx_and_dead_flag() -> None:
    list_bytes = (FIXTURES / "src" / "components" / "InvoiceList.tsx").read_bytes()
    res = parse_typescript_file(
        "web-portal", "src/components/InvoiceList.tsx", list_bytes, "sha_ts2"
    )
    comp = next(n for n in res.nodes if n.name == "InvoiceList")
    assert comp.node_type == "component"
    assert comp.metadata["is_exported"] is True

    calls = {r.raw_target for r in res.references if r.ref_type == "CALL"}
    assert "useInvoices" in calls
    assert "InvoiceDetail" in calls

    fmt_bytes = (FIXTURES / "src" / "utils" / "format.ts").read_bytes()
    fmt_res = parse_typescript_file("web-portal", "src/utils/format.ts", fmt_bytes, "sha_ts3")
    exported_fn = next(n for n in fmt_res.nodes if n.name == "formatCurrency")
    dead_fn = next(n for n in fmt_res.nodes if n.name == "legacyFormatCents")
    assert exported_fn.metadata["is_exported"] is True
    assert dead_fn.metadata["is_exported"] is False


def test_typescript_parser_extracts_express_routes() -> None:
    express_code = b"""
import express from 'express';
const router = express.Router();
router.post('/webhooks/:provider', async (req, res) => {
  handleWebhook(req.body);
  res.json({ ok: true });
});
"""
    res = parse_typescript_file("gateway", "src/routes.ts", express_code, "sha_exp")
    ep = next(n for n in res.nodes if n.node_type == "api_endpoint")
    assert ep.normalized_route == "POST /webhooks/:param"
    assert any(r.ref_type == "CALL" and r.raw_target == "handleWebhook" for r in res.references)
