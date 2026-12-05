"""Tests for Phase 3 Codebase Analysis Engine and endpoints."""

import hashlib
import io
import json
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient

from app.services.codebase_analyzer import CodebaseAnalysisEngine


def _build_zip_bytes(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return buf.getvalue()


def _snapshot_tree_hashes(root: Path) -> dict[str, str]:
    snapshot: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            snapshot[p.relative_to(root).as_posix()] = hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
    return snapshot


def test_python_fastapi_codebase_analysis_and_non_mutation(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Analyze a multi-module Python FastAPI + SQLAlchemy + pytest repo without modifying it."""
    repo_dir = tmp_path / "shopping-app"
    (repo_dir / "app" / "products").mkdir(parents=True)
    (repo_dir / "app" / "cart").mkdir(parents=True)
    (repo_dir / "app" / "checkout").mkdir(parents=True)
    (repo_dir / "app" / "users").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)

    (repo_dir / "requirements.txt").write_text("fastapi\nsqlalchemy\npytest\n", encoding="utf-8")
    (repo_dir / "app" / "main.py").write_text(
        "from fastapi import FastAPI\n"
        "from app.cart.routes import router as cart_router\n"
        "app = FastAPI()\n"
        "app.include_router(cart_router)\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "products" / "models.py").write_text(
        "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n"
        "class Base(DeclarativeBase): pass\n"
        "class Product(Base):\n"
        "    id: Mapped[int] = mapped_column(primary_key=True)\n"
        "    price_cents: Mapped[int] = mapped_column()\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "products" / "service.py").write_text(
        "def get_product(product_id: int) -> dict:\n"
        "    return {'id': product_id, 'price_cents': 1000}\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "cart" / "service.py").write_text(
        "from app.products.service import get_product\n"
        "def add_item(cart_id: str, product_id: int, qty: int) -> dict:\n"
        "    prod = get_product(product_id)\n"
        "    return {'cart_id': cart_id, 'total': prod['price_cents'] * qty}\n"
        "def remove_item(cart_id: str, product_id: int) -> bool:\n"
        "    return True\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "cart" / "routes.py").write_text(
        "from fastapi import APIRouter\n"
        "from .service import add_item\n"
        "router = APIRouter(prefix='/cart')\n"
        "@router.post('/items')\n"
        "async def post_cart_item(product_id: int, qty: int = 1):\n"
        "    return add_item('default', product_id, qty)\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "checkout" / "service.py").write_text(
        "from app.cart.service import add_item\n"
        "from app.users.models import User\n"
        "def complete_checkout(user_id: int) -> dict:\n"
        "    return {'user_id': user_id, 'status': 'paid'}\n",
        encoding="utf-8",
    )
    (repo_dir / "app" / "users" / "models.py").write_text(
        "from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column\n"
        "class Base(DeclarativeBase): pass\n"
        "class User(Base):\n"
        "    id: Mapped[int] = mapped_column(primary_key=True)\n"
        "    email: Mapped[str] = mapped_column()\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "test_cart.py").write_text(
        "import pytest\n"
        "from app.cart.service import add_item, remove_item\n"
        "def test_add_item():\n"
        "    assert add_item('c1', 1, 2)['total'] == 2000\n"
        "def test_remove_item():\n"
        "    assert remove_item('c1', 1) is True\n",
        encoding="utf-8",
    )

    before_hashes = _snapshot_tree_hashes(repo_dir)

    import_resp = client.post(
        "/api/repositories/import",
        json={"source_type": "local_path", "source": str(repo_dir)},
    )
    assert import_resp.status_code == 201, import_resp.text
    repo_id = import_resp.json()["repository"]["id"]

    analyze_resp = client.post(f"/api/repositories/{repo_id}/codebase-analysis")
    assert analyze_resp.status_code == 200, analyze_resp.text
    report = analyze_resp.json()

    assert report["repository_name"] == "shopping-app"
    assert report["primary_language"] == "Python"
    assert report["indexed_files_count"] == 8

    modules_by_name = {m["name"]: m for m in report["modules"]}
    assert {"cart", "checkout", "products", "users"}.issubset(modules_by_name.keys())
    assert "add_item" in modules_by_name["cart"]["functions"]
    assert "remove_item" in modules_by_name["cart"]["functions"]
    assert "products" in modules_by_name["cart"]["dependencies"]
    assert "cart" in modules_by_name["checkout"]["dependencies"]
    assert "users" in modules_by_name["checkout"]["dependencies"]

    # Endpoints & DB models
    endpoint_paths = {(ep["method"], ep["path"]) for ep in report["api_endpoints"]}
    assert ("POST", "/cart/items") in endpoint_paths

    model_names = {m["name"] for m in report["database_models"]}
    assert {"Product", "User"}.issubset(model_names)

    # Test discovery & static coverage
    assert report["test_coverage"]["total_test_files"] == 1
    assert report["test_coverage"]["total_test_cases"] == 2
    assert "cart" in report["test_coverage"]["covered_modules"]
    assert "checkout" in report["test_coverage"]["uncovered_modules"]

    # Extension opportunities, compatible interfaces & risks
    opp_modules = {opp["module"] for opp in report["extension_opportunities"]}
    assert "cart" in opp_modules
    assert len(report["files_likely_to_modify"]) >= 1
    assert any(i["kind"] == "api_endpoint" for i in report["compatible_interfaces"])
    assert any(i["kind"] == "database_model" for i in report["compatible_interfaces"])
    assert len(report["risky_modifications"]) >= 1

    # Persisted GET endpoint returns identical report
    get_resp = client.get(f"/api/repositories/{repo_id}/codebase-analysis")
    assert get_resp.status_code == 200
    assert get_resp.json()["repository_id"] == repo_id

    # Original imported repo must remain completely unmodified
    after_hashes = _snapshot_tree_hashes(repo_dir)
    assert before_hashes == after_hashes


def test_typescript_javascript_tree_sitter_codebase_analysis(client: TestClient) -> None:
    """Analyze a TypeScript/JavaScript Express + Mongoose + Vitest repo using tree-sitter."""
    zip_bytes = _build_zip_bytes(
        {
            "package.json": json.dumps(
                {
                    "name": "orders-ts",
                    "dependencies": {"express": "^4.19.0", "mongoose": "^8.0.0"},
                    "devDependencies": {"typescript": "^5.6.0", "vitest": "^2.1.0"},
                }
            ),
            "src/orders/model.ts": (
                "import { Schema } from 'mongoose';\n"
                "export interface OrderItem { sku: string; qty: number; }\n"
                "export const OrderSchema = new Schema({ status: String });\n"
            ),
            "src/orders/service.ts": (
                "import { OrderSchema } from './model';\n"
                "export async function createOrder(sku: string) {\n"
                "  return { sku, schema: Boolean(OrderSchema) };\n"
                "}\n"
            ),
            "src/routes/orders.ts": (
                "import express from 'express';\n"
                "import { createOrder } from '../orders/service';\n"
                "const router = express.Router();\n"
                "router.get('/orders', listOrders);\n"
                "router.post('/orders', createOrder);\n"
                "function listOrders() { return []; }\n"
            ),
            "tests/orders.test.ts": (
                "import { describe, it, expect } from 'vitest';\n"
                "import { createOrder } from '../src/orders/service';\n"
                "describe('orders', () => {\n"
                "  it('creates an order', async () => {\n"
                "    expect(await createOrder('A1')).toBeTruthy();\n"
                "  });\n"
                "});\n"
            ),
        }
    )

    import_resp = client.post(
        "/api/repositories/import",
        files={"file": ("orders-ts.zip", zip_bytes, "application/zip")},
    )
    assert import_resp.status_code == 201, import_resp.text
    repo_id = import_resp.json()["repository"]["id"]

    # GET triggers analysis on demand when not yet persisted
    report_resp = client.get(f"/api/repositories/{repo_id}/codebase-analysis")
    assert report_resp.status_code == 200, report_resp.text
    report = report_resp.json()

    assert report["primary_language"] == "TypeScript"
    modules = {m["name"]: m for m in report["modules"]}
    assert "orders" in modules
    assert "routes" in modules
    assert "orders" in modules["routes"]["dependencies"]
    assert "createOrder" in modules["orders"]["functions"]
    assert "OrderItem" in modules["orders"]["classes"]

    endpoints = {(ep["method"], ep["path"]) for ep in report["api_endpoints"]}
    assert ("GET", "/orders") in endpoints
    assert ("POST", "/orders") in endpoints
    assert any(m["name"] == "OrderSchema" and m["orm"] == "Mongoose" for m in report["database_models"])
    assert report["test_coverage"]["total_test_cases"] == 1
    assert "orders" in report["test_coverage"]["covered_modules"]


def test_go_codebase_analysis_and_missing_repo_404(
    client: TestClient, tmp_path: Path
) -> None:
    """Verify Go structural analysis and 404 handling for missing repository."""
    go_dir = tmp_path / "billing-go"
    (go_dir / "internal" / "billing").mkdir(parents=True)
    (go_dir / "go.mod").write_text("module example.com/billing\ngo 1.22\n", encoding="utf-8")
    (go_dir / "internal" / "billing" / "handler.go").write_text(
        'package billing\nimport "github.com/gin-gonic/gin"\n'
        "type Invoice struct { ID string }\n"
        "func CreateInvoice() {}\n"
        'func Register(r *gin.Engine) { r.POST("/invoices", CreateInvoice) }\n',
        encoding="utf-8",
    )
    (go_dir / "internal" / "billing" / "handler_test.go").write_text(
        'package billing\nimport "testing"\nfunc TestCreateInvoice(t *testing.T) {}\n',
        encoding="utf-8",
    )

    engine = CodebaseAnalysisEngine()
    report = engine.analyze(
        go_dir,
        repository_id="go-1",
        repository_name="billing-go",
        primary_language="Go",
    )
    assert report.primary_language == "Go"
    assert len(report.modules) == 1
    assert report.modules[0].name == "billing"
    assert "CreateInvoice" in report.modules[0].functions
    assert any(ep.method == "POST" and ep.path == "/invoices" for ep in report.api_endpoints)
    assert report.test_coverage.total_test_cases == 1
    assert any(opp.module == "billing" for opp in report.extension_opportunities)

    assert client.post("/api/repositories/does-not-exist/codebase-analysis").status_code == 404
    assert client.get("/api/repositories/does-not-exist/codebase-analysis").status_code == 404
