"""Generate a real demonstration dataset and sample challenge package in generated_challenges/demo_sample/."""

import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.database.session import create_db_engine, init_db  # noqa: E402
from app.models.challenge import ChallengeRecord  # noqa: E402
from app.models.repository import Repository  # noqa: E402
from app.schemas.benchmark import BenchmarkRunRequest  # noqa: E402
from app.services.benchmark_engine import BenchmarkEvaluationEngine  # noqa: E402
from app.services.package_exporter import ChallengePackageExporter  # noqa: E402
from app.services.repository_ingestion import RepositoryIngestionService  # noqa: E402


def _create_python_repo(repo_dir: Path, *, modules: list[str], framework: str) -> None:
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "app").mkdir(parents=True)
    (repo_dir / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo_dir / "README.md").write_text(f"# {repo_dir.name}\nBuilt with {framework}.\n", encoding="utf-8")
    (repo_dir / "requirements.txt").write_text(f"{framework.lower()}\npytest\n", encoding="utf-8")

    test_imports = []
    test_funcs = []
    for mod in modules:
        (repo_dir / "app" / mod).mkdir(parents=True)
        (repo_dir / "app" / mod / "__init__.py").write_text("", encoding="utf-8")
        (repo_dir / "app" / mod / "service.py").write_text(
            f"def get_{mod}_summary(item_id: int) -> dict[str, object]:\n"
            f"    return {{'module': '{mod}', 'item_id': item_id, 'active': True}}\n",
            encoding="utf-8",
        )
        test_imports.append(f"from app.{mod}.service import get_{mod}_summary")
        test_funcs.append(
            f"def test_{mod}_baseline() -> None:\n    assert get_{mod}_summary(1)['active'] is True\n"
        )

    (repo_dir / "tests" / "test_baseline.py").write_text(
        "\n".join(test_imports) + "\n\n" + "\n".join(test_funcs),
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=repo_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "demo@example.com"], cwd=repo_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Demo"], cwd=repo_dir, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial baseline"], cwd=repo_dir, check=True, capture_output=True)


def _create_ts_repo(repo_dir: Path) -> None:
    (repo_dir / "src" / "components").mkdir(parents=True)
    (repo_dir / "src" / "hooks").mkdir(parents=True)
    (repo_dir / "src" / "orders").mkdir(parents=True)
    (repo_dir / "src" / "routes").mkdir(parents=True)
    (repo_dir / "tests").mkdir(parents=True)
    (repo_dir / "README.md").write_text("# orders-web\nTypeScript React + Express storefront.\n", encoding="utf-8")
    (repo_dir / "package.json").write_text(
        json.dumps(
            {
                "name": "orders-web",
                "dependencies": {"react": "^18.3.1", "express": "^4.19.0"},
                "devDependencies": {"typescript": "^5.6.0", "vitest": "^2.1.0"},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (repo_dir / "src" / "components" / "OrderList.tsx").write_text("export function OrderList() { return null; }\n", encoding="utf-8")
    (repo_dir / "src" / "hooks" / "useOrders.ts").write_text("export function useOrders() { return []; }\n", encoding="utf-8")
    (repo_dir / "src" / "orders" / "service.ts").write_text("export function calcOrder(n: number) { return n * 10; }\n", encoding="utf-8")
    (repo_dir / "src" / "routes" / "orders.ts").write_text(
        "import express from 'express';\nconst router = express.Router();\n"
        "router.get('/orders', listOrders);\nfunction listOrders() { return []; }\n",
        encoding="utf-8",
    )
    (repo_dir / "tests" / "orders.test.ts").write_text(
        "import { it, expect } from 'vitest';\nit('ok', () => expect(1).toBe(1));\n",
        encoding="utf-8",
    )


async def main() -> None:
    demo_out = BACKEND_DIR.parent / "generated_challenges" / "demo_sample"
    if demo_out.exists():
        shutil.rmtree(demo_out, ignore_errors=True)
    demo_out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_str:
        tmp_root = Path(tmp_str)
        settings = Settings(
            app_env="test",
            database_url=f"sqlite:///{tmp_root / 'demo.db'}",
            repositories_storage_dir=tmp_root / "repos",
            challenges_output_dir=tmp_root / "challenges",
            allow_local_repo_import=True,
        )
        engine = create_db_engine(settings.database_url)
        init_db(engine)
        SessionMaker = sessionmaker(autocommit=False, autoflush=False, bind=engine)

        try:
            with SessionMaker() as db:
                ingestion = RepositoryIngestionService(settings)

                r1 = tmp_root / "src_shopping"
                _create_python_repo(r1, modules=["products", "cart", "checkout", "users"], framework="FastAPI")
                ingestion.import_local_path(db, local_path=str(r1), name="shopping-app")

                r2 = tmp_root / "src_inventory"
                _create_python_repo(r2, modules=["warehouse", "suppliers", "orders", "alerts"], framework="Flask")
                ingestion.import_local_path(db, local_path=str(r2), name="inventory-api")

                r3 = tmp_root / "src_orders_web"
                _create_ts_repo(r3)
                ingestion.import_local_path(db, local_path=str(r3), name="orders-web")

                bench = BenchmarkEvaluationEngine(settings)
                report = await bench.run_experiment_async(
                    db,
                    request=BenchmarkRunRequest(
                        challenges_per_repo=10,
                        repeat_runs=2,
                        seed=42,
                        temperature=0.2,
                        run_reference_and_tests=True,
                    ),
                )

                (demo_out / "benchmark_report.json").write_text(
                    json.dumps(report.model_dump(mode="json"), indent=2),
                    encoding="utf-8",
                )

                # Export one validated challenge as a reusable demo package
                first_repo = db.query(Repository).filter(Repository.name == "shopping-app").one()
                first_ch = (
                    db.query(ChallengeRecord)
                    .filter(
                        ChallengeRecord.repository_id == first_repo.id,
                        ChallengeRecord.status == "approved",
                    )
                    .first()
                )
                if first_ch is not None:
                    exporter = ChallengePackageExporter(settings)
                    full_zip = exporter.export_package(
                        db,
                        challenge=first_ch,
                        repository=first_repo,
                        include_hidden=True,
                        output_dir=demo_out,
                    )
                    pkg_dir = demo_out / "sample_challenge_package"
                    with zipfile.ZipFile(full_zip, "r") as zf:
                        zf.extractall(pkg_dir)

                print(
                    json.dumps(
                        {
                            "benchmark_id": report.id,
                            "status": report.status,
                            "repositories": len(report.dataset_details),
                            "challenges_generated": sum(
                                r.generated_challenges for r in report.per_repository_results
                            ),
                            "metrics": report.metrics.model_dump(mode="json"),
                            "reproducibility": {
                                "comparisons": report.reproducibility_report.comparisons_count,
                                "equivalent": report.reproducibility_report.equivalent_count,
                                "rate": report.reproducibility_report.reproducibility_rate,
                            },
                            "fault_injection": {
                                "injected": report.test_effectiveness_report.total_faults_injected,
                                "detected": report.test_effectiveness_report.faults_detected,
                                "rate": report.test_effectiveness_report.fault_detection_rate,
                            },
                        },
                        indent=2,
                    )
                )
        finally:
            engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
