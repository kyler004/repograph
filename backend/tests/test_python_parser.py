from pathlib import Path

from app.indexer.python_parser import parse_python_file

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "billing_api"


def test_python_parser_extracts_routes_calls_and_private_symbols() -> None:
    invoices_bytes = (FIXTURES / "app" / "routes" / "invoices.py").read_bytes()
    res = parse_python_file("billing-api", "app/routes/invoices.py", invoices_bytes, "sha111")

    node_types = {n.qualified_name: n for n in res.nodes}
    assert "billing-api:app/routes/invoices.py" in node_types
    assert node_types["billing-api:app/routes/invoices.py:create_invoice"].node_type == "api_endpoint"
    assert (
        node_types["billing-api:app/routes/invoices.py:create_invoice"].normalized_route
        == "POST /invoices"
    )
    assert (
        node_types["billing-api:app/routes/invoices.py:pay_invoice"].normalized_route
        == "POST /invoices/:param/pay"
    )
    assert (
        node_types["billing-api:app/routes/invoices.py:archive_invoice_legacy"].normalized_route
        == "DELETE /invoices/:param/archive"
    )

    call_targets = {(r.source_qualified_name, r.raw_target) for r in res.references if r.ref_type == "CALL"}
    assert (
        "billing-api:app/routes/invoices.py:create_invoice",
        "create_invoice_record",
    ) in call_targets


def test_python_parser_extracts_inheritance_and_private_flag() -> None:
    model_bytes = (FIXTURES / "app" / "models" / "invoice.py").read_bytes()
    res = parse_python_file("billing-api", "app/models/invoice.py", model_bytes, "sha222")

    inherits = [r for r in res.references if r.ref_type == "INHERIT"]
    assert any(
        r.source_qualified_name == "billing-api:app/models/invoice.py:Invoice"
        and r.raw_target == "BaseEntity"
        for r in inherits
    )

    svc_bytes = (FIXTURES / "app" / "services" / "billing_service.py").read_bytes()
    svc_res = parse_python_file(
        "billing-api", "app/services/billing_service.py", svc_bytes, "sha333"
    )
    legacy_node = next(n for n in svc_res.nodes if n.name == "_legacy_reconcile")
    assert legacy_node.metadata["is_exported"] is False
    public_node = next(n for n in svc_res.nodes if n.name == "create_invoice_record")
    assert public_node.metadata["is_exported"] is True
