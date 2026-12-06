from app.indexer.route_normalizer import (
    join_route_prefix,
    normalize_path,
    normalize_route,
    routes_match,
)


def test_normalize_path_dynamic_params() -> None:
    assert normalize_path("/users/{user_id}") == "/users/:param"
    assert normalize_path("/users/:userId") == "/users/:param"
    assert normalize_path("/users/<int:user_id>") == "/users/:param"
    assert normalize_path("/invoices/${invoiceId}/pay") == "/invoices/:param/pay"
    assert normalize_path("/orders/12345/items") == "/orders/:param/items"
    assert (
        normalize_path("/items/550e8400-e29b-41d4-a716-446655440000")
        == "/items/:param"
    )


def test_normalize_path_strips_origin_query_and_base_vars() -> None:
    assert (
        normalize_path("https://billing.internal/api/v1/invoices/42?expand=lines#top")
        == "/api/v1/invoices/:param"
    )
    assert normalize_path("${API_BASE}/api/v1/customers/${id}") == "/api/v1/customers/:param"
    assert normalize_path("{base_url}/invoices/") == "/invoices"
    assert normalize_path("/") == "/"


def test_join_route_prefix_and_normalize_route() -> None:
    joined = join_route_prefix("/api/v1", join_route_prefix("/invoices", "/{invoice_id}/pay"))
    assert normalize_route("post", joined) == "POST /api/v1/invoices/:param/pay"


def test_routes_match_exact_and_api_prefix_tolerance() -> None:
    assert routes_match("POST /api/v1/invoices", "POST /api/v1/invoices") == (True, 1.00)
    assert routes_match("GET /invoices/:param", "GET /api/v1/invoices/:param") == (True, 0.85)
    assert routes_match("POST /invoices", "GET /invoices") == (False, 0.0)
