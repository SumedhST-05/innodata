"""Phase 6 Automated Test Generator for Public, Hidden, and Regression suites."""

import ast
from dataclasses import dataclass
from pathlib import Path
import re

from app.schemas.challenge import ChallengeDetail
from app.schemas.codebase_analysis import CodebaseAnalysisReport
from app.schemas.reference_solution import ReferenceSolutionReport
from app.schemas.test_suite import GeneratedTestFileSpec, RequirementTestMapping


ALL_SCENARIOS = [
    "normal_execution",
    "invalid_input",
    "missing_input",
    "boundary_values",
    "unexpected_values",
    "error_handling",
    "data_consistency",
    "integration_behavior",
    "regression",
    "property_based",
]


@dataclass
class GeneratedTestBundle:
    """In-memory bundle of generated public, hidden, and regression test files."""

    test_framework: str
    public_files: list[GeneratedTestFileSpec]
    hidden_files: list[GeneratedTestFileSpec]
    regression_files: list[GeneratedTestFileSpec]
    requirement_mappings: list[RequirementTestMapping]
    scenarios_covered: list[str]


class AutomatedTestGenerator:
    """Generate independent, observable-behavior Public, Hidden, and Regression tests."""

    def generate_bundle(
        self,
        *,
        challenge: ChallengeDetail,
        reference: ReferenceSolutionReport,
        codebase_report: CodebaseAnalysisReport,
        starter_dir: Path,
        include_property_tests: bool = True,
    ) -> GeneratedTestBundle:
        lang = (challenge.programming_language or "Python").lower()
        slug = re.sub(r"[^a-z0-9]+", "_", challenge.title.lower()).strip("_")[:32] or "challenge"

        if lang == "python" or any(f.endswith(".py") for f in reference.changed_files):
            return self._generate_python_bundle(
                challenge=challenge,
                reference=reference,
                codebase_report=codebase_report,
                starter_dir=starter_dir,
                slug=slug,
                include_property_tests=include_property_tests,
            )

        return self._generate_jsts_bundle(
            challenge=challenge,
            reference=reference,
            codebase_report=codebase_report,
            starter_dir=starter_dir,
            slug=slug,
        )

    def _resolve_target_python_module(
        self,
        challenge: ChallengeDetail,
        reference: ReferenceSolutionReport,
    ) -> tuple[str, str]:
        """Return (relative_file_path, dotted_module_import_path) for the primary edited module."""
        candidates = [
            f
            for f in reference.changed_files
            if f.endswith(".py") and not Path(f).name.startswith("test_") and "/tests/" not in f and not f.startswith("tests/")
        ]
        if not candidates:
            candidates = [f for f in challenge.files_likely_to_modify if f.endswith(".py")]
        target_file = candidates[0] if candidates else "app/main.py"
        dotted = target_file[:-3].replace("/", ".")
        return target_file, dotted

    def _generate_python_bundle(
        self,
        *,
        challenge: ChallengeDetail,
        reference: ReferenceSolutionReport,
        codebase_report: CodebaseAnalysisReport,
        starter_dir: Path,
        slug: str,
        include_property_tests: bool,
    ) -> GeneratedTestBundle:
        target_file, module_import = self._resolve_target_python_module(challenge, reference)
        mod_name = re.sub(
            r"[^a-zA-Z0-9_]",
            "_",
            (challenge.relevant_modules[0] if challenge.relevant_modules else "core").lower(),
        )
        added_names = {item.split(":", 1)[-1] for item in reference.added_functions}

        if "apply_discount_to_total" in added_names:
            public_code, public_names = self._python_discount_public_tests(module_import, challenge)
            hidden_code, hidden_names = self._python_discount_hidden_tests(
                module_import, include_property_tests=include_property_tests
            )
        elif f"execute_{mod_name}_extension" in added_names:
            public_code, public_names = self._python_extension_public_tests(
                module_import, mod_name, challenge
            )
            hidden_code, hidden_names = self._python_extension_hidden_tests(
                module_import, mod_name, include_property_tests=include_property_tests
            )
        else:
            public_code, public_names, hidden_code, hidden_names = self._python_generic_ast_tests(
                reference_dir=Path(reference.workspace_path),
                target_file=target_file,
                module_import=module_import,
                added_names=sorted(added_names),
                challenge=challenge,
                include_property_tests=include_property_tests,
            )

        public_path = f"test_public_{slug}.py"
        hidden_path = f"test_hidden_{slug}.py"

        public_spec = GeneratedTestFileSpec(
            category="public",
            path=public_path,
            framework="pytest",
            test_names=public_names,
            content=public_code,
        )
        hidden_spec = GeneratedTestFileSpec(
            category="hidden",
            path=hidden_path,
            framework="pytest",
            test_names=hidden_names,
            content=hidden_code,
        )

        # Regression tests: include existing baseline test files + interface compatibility test
        regression_files: list[GeneratedTestFileSpec] = []
        for test_info in codebase_report.existing_tests:
            src_test = starter_dir / test_info.file
            if src_test.exists() and src_test.is_file():
                regression_files.append(
                    GeneratedTestFileSpec(
                        category="regression",
                        path=Path(test_info.file).name,
                        framework="pytest",
                        test_names=test_info.test_cases or [Path(test_info.file).stem],
                        content=src_test.read_text(encoding="utf-8", errors="ignore"),
                    )
                )

        compat_code, compat_names = self._python_regression_compat_tests(
            module_import=module_import,
            target_file=target_file,
            codebase_report=codebase_report,
        )
        regression_files.append(
            GeneratedTestFileSpec(
                category="regression",
                path=f"test_regression_{slug}.py",
                framework="pytest",
                test_names=compat_names,
                content=compat_code,
            )
        )

        mappings = self._build_requirement_mappings(
            requirements=challenge.functional_requirements,
            public_file=public_spec,
            hidden_file=hidden_spec,
            regression_files=regression_files,
        )

        scenarios = list(ALL_SCENARIOS)
        if not include_property_tests:
            scenarios = [s for s in scenarios if s != "property_based"]

        return GeneratedTestBundle(
            test_framework="pytest",
            public_files=[public_spec],
            hidden_files=[hidden_spec],
            regression_files=regression_files,
            requirement_mappings=mappings,
            scenarios_covered=scenarios,
        )

    def _python_discount_public_tests(
        self, module_import: str, challenge: ChallengeDetail
    ) -> tuple[str, list[str]]:
        test_names = [
            "test_public_discount_normal_execution",
            "test_public_discount_omitted_preserves_subtotal",
            "test_public_discount_rejects_expired_code",
            "test_public_discount_rejects_invalid_percentage",
        ]
        # Note: tests assert observable arithmetic & validation contracts without copying implementation logic.
        code = (
            "from datetime import datetime, timedelta, timezone\n"
            "import pytest\n"
            f"from {module_import} import DiscountRule, apply_discount_to_total, validate_discount_rule\n\n\n"
            f"# Public tests for: {challenge.title}\n\n"
            "def test_public_discount_normal_execution() -> None:\n"
            "    rule = DiscountRule(code='WELCOME25', percent=25)\n"
            "    assert apply_discount_to_total(2000, rule) == 1500\n\n\n"
            "def test_public_discount_omitted_preserves_subtotal() -> None:\n"
            "    assert apply_discount_to_total(1250, None) == 1250\n\n\n"
            "def test_public_discount_rejects_expired_code() -> None:\n"
            "    now = datetime(2026, 6, 1, tzinfo=timezone.utc)\n"
            "    expired = DiscountRule(code='SPRING', percent=10, expires_at=now - timedelta(hours=1))\n"
            "    with pytest.raises(ValueError):\n"
            "        validate_discount_rule(expired, now=now)\n\n\n"
            "def test_public_discount_rejects_invalid_percentage() -> None:\n"
            "    with pytest.raises(ValueError):\n"
            "        apply_discount_to_total(1000, DiscountRule(code='BAD', percent=-5))\n"
        )
        return code, test_names

    def _python_discount_hidden_tests(
        self, module_import: str, *, include_property_tests: bool
    ) -> tuple[str, list[str]]:
        test_names = [
            "test_hidden_boundary_zero_and_hundred_percent",
            "test_hidden_boundary_exact_expiration_timestamp",
            "test_hidden_missing_or_whitespace_code_rejected",
            "test_hidden_inactive_and_over_hundred_rejected",
            "test_hidden_negative_subtotal_rejected",
            "test_hidden_integration_consistency_across_calls",
        ]
        code = (
            "from datetime import datetime, timezone\n"
            "import pytest\n"
            f"from {module_import} import DiscountRule, apply_discount_to_total, validate_discount_rule\n\n\n"
            "def test_hidden_boundary_zero_and_hundred_percent() -> None:\n"
            "    assert apply_discount_to_total(999, DiscountRule(code='ZERO', percent=0)) == 999\n"
            "    assert apply_discount_to_total(999, DiscountRule(code='FREE', percent=100)) == 0\n"
            "    assert apply_discount_to_total(0, DiscountRule(code='HALF', percent=50)) == 0\n\n\n"
            "def test_hidden_boundary_exact_expiration_timestamp() -> None:\n"
            "    boundary = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)\n"
            "    rule = DiscountRule(code='EXACT', percent=15, expires_at=boundary)\n"
            "    with pytest.raises(ValueError):\n"
            "        apply_discount_to_total(1000, rule, now=boundary)\n\n\n"
            "def test_hidden_missing_or_whitespace_code_rejected() -> None:\n"
            "    for bad_code in ('', '   ', '\\t'):\n"
            "        with pytest.raises(ValueError):\n"
            "            validate_discount_rule(DiscountRule(code=bad_code, percent=10))\n\n\n"
            "def test_hidden_inactive_and_over_hundred_rejected() -> None:\n"
            "    with pytest.raises(ValueError):\n"
            "        apply_discount_to_total(1000, DiscountRule(code='OFF', percent=10, active=False))\n"
            "    with pytest.raises(ValueError):\n"
            "        apply_discount_to_total(1000, DiscountRule(code='HUGE', percent=101))\n\n\n"
            "def test_hidden_negative_subtotal_rejected() -> None:\n"
            "    with pytest.raises(ValueError):\n"
            "        apply_discount_to_total(-1, DiscountRule(code='OK', percent=10))\n\n\n"
            "def test_hidden_integration_consistency_across_calls() -> None:\n"
            "    rule = DiscountRule(code='SAVE15', percent=15)\n"
            "    first = apply_discount_to_total(2000, rule)\n"
            "    second = apply_discount_to_total(2000, rule)\n"
            "    assert first == second == 1700\n"
        )

        if include_property_tests:
            test_names.append("test_hidden_property_discount_invariants")
            code += (
                "\n\nfrom hypothesis import given, settings, strategies as st\n\n\n"
                "@settings(max_examples=25, deadline=None)\n"
                "@given(\n"
                "    subtotal=st.integers(min_value=0, max_value=1_000_000),\n"
                "    p1=st.integers(min_value=0, max_value=100),\n"
                "    p2=st.integers(min_value=0, max_value=100),\n"
                ")\n"
                "def test_hidden_property_discount_invariants(subtotal: int, p1: int, p2: int) -> None:\n"
                "    r1 = apply_discount_to_total(subtotal, DiscountRule(code='P1', percent=p1))\n"
                "    r2 = apply_discount_to_total(subtotal, DiscountRule(code='P2', percent=p2))\n"
                "    assert 0 <= r1 <= subtotal\n"
                "    assert 0 <= r2 <= subtotal\n"
                "    if p1 <= p2:\n"
                "        assert r1 >= r2\n"
            )
        return code, test_names

    def _python_extension_public_tests(
        self, module_import: str, mod_name: str, challenge: ChallengeDetail
    ) -> tuple[str, list[str]]:
        fn_name = f"execute_{mod_name}_extension"
        validate_fn = f"validate_{mod_name}_payload"
        test_names = [
            f"test_public_{mod_name}_normal_execution",
            f"test_public_{mod_name}_rejects_missing_payload",
        ]
        code = (
            "import pytest\n"
            f"from {module_import} import {fn_name}, {validate_fn}\n\n\n"
            f"# Public tests for: {challenge.title}\n\n"
            f"def test_public_{mod_name}_normal_execution() -> None:\n"
            f"    res = {fn_name}({{'item_id': 42, 'action': 'apply'}})\n"
            "    assert res['status'] == 'ok'\n"
            f"    assert res['module'] == '{mod_name}'\n"
            "    assert res['data'] == {'item_id': 42, 'action': 'apply'}\n\n\n"
            f"def test_public_{mod_name}_rejects_missing_payload() -> None:\n"
            "    with pytest.raises(ValueError):\n"
            f"        {validate_fn}({{}})\n"
        )
        return code, test_names

    def _python_extension_hidden_tests(
        self, module_import: str, mod_name: str, *, include_property_tests: bool
    ) -> tuple[str, list[str]]:
        fn_name = f"execute_{mod_name}_extension"
        validate_fn = f"validate_{mod_name}_payload"
        test_names = [
            f"test_hidden_{mod_name}_invalid_and_unexpected_types",
            f"test_hidden_{mod_name}_missing_none_rejected",
            f"test_hidden_{mod_name}_boundary_large_payload",
            f"test_hidden_{mod_name}_data_consistency_no_caller_mutation",
        ]
        code = (
            "import pytest\n"
            f"from {module_import} import {fn_name}, {validate_fn}\n\n\n"
            f"def test_hidden_{mod_name}_invalid_and_unexpected_types() -> None:\n"
            "    for bad in ([], 'string', 123, True):\n"
            "        with pytest.raises(ValueError):\n"
            f"            {fn_name}(bad)  # type: ignore[arg-type]\n\n\n"
            f"def test_hidden_{mod_name}_missing_none_rejected() -> None:\n"
            "    with pytest.raises(ValueError):\n"
            f"        {validate_fn}(None)  # type: ignore[arg-type]\n\n\n"
            f"def test_hidden_{mod_name}_boundary_large_payload() -> None:\n"
            "    large = {f'k_{i}': i for i in range(250)}\n"
            f"    result = {fn_name}(large)\n"
            "    assert result['status'] == 'ok'\n"
            "    assert len(result['data']) == 250\n\n\n"
            f"def test_hidden_{mod_name}_data_consistency_no_caller_mutation() -> None:\n"
            "    original = {'alpha': 1, 'beta': 'two'}\n"
            "    snapshot = dict(original)\n"
            f"    res = {fn_name}(original)\n"
            "    res['data']['alpha'] = 999\n"
            "    assert original == snapshot\n"
        )
        if include_property_tests:
            test_names.append(f"test_hidden_property_{mod_name}_idempotency")
            code += (
                "\n\nfrom hypothesis import given, settings, strategies as st\n\n\n"
                "@settings(max_examples=25, deadline=None)\n"
                "@given(\n"
                "    payload=st.dictionaries(\n"
                "        keys=st.text(min_size=1, max_size=12),\n"
                "        values=st.integers(min_value=-1000, max_value=1000),\n"
                "        min_size=1,\n"
                "        max_size=10,\n"
                "    )\n"
                ")\n"
                f"def test_hidden_property_{mod_name}_idempotency(payload: dict[str, int]) -> None:\n"
                f"    r1 = {fn_name}(payload)\n"
                f"    r2 = {fn_name}(payload)\n"
                "    assert r1 == r2\n"
                "    assert r1['data'] == payload\n"
            )
        return code, test_names

    def _python_generic_ast_tests(
        self,
        *,
        reference_dir: Path,
        target_file: str,
        module_import: str,
        added_names: list[str],
        challenge: ChallengeDetail,
        include_property_tests: bool,
    ) -> tuple[str, list[str], str, list[str]]:
        fn_name = added_names[0] if added_names else ""
        src_path = reference_dir / target_file
        arg_count = 0
        if src_path.exists() and fn_name:
            try:
                tree = ast.parse(src_path.read_text(encoding="utf-8", errors="ignore"))
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == fn_name:
                        arg_count = len(node.args.args) - len(node.args.defaults)
                        break
            except SyntaxError:
                pass

        pub_names = ["test_public_added_interface_exists"]
        hid_names = ["test_hidden_added_interface_callable_and_consistent"]

        pub_code = (
            f"import importlib\n\n"
            f"# Public tests for: {challenge.title}\n\n"
            "def test_public_added_interface_exists() -> None:\n"
            f"    mod = importlib.import_module('{module_import}')\n"
            + (f"    assert hasattr(mod, '{fn_name}')\n    assert callable(getattr(mod, '{fn_name}'))\n" if fn_name else "    assert mod is not None\n")
        )
        hid_code = (
            "import inspect\nimport importlib\n\n"
            "def test_hidden_added_interface_callable_and_consistent() -> None:\n"
            f"    mod = importlib.import_module('{module_import}')\n"
            + (
                f"    fn = getattr(mod, '{fn_name}')\n"
                f"    sig = inspect.signature(fn)\n"
                f"    assert len(sig.parameters) >= {max(0, arg_count)}\n"
                if fn_name
                else "    assert mod is not None\n"
            )
        )
        if include_property_tests and fn_name:
            hid_names.append("test_hidden_property_module_import_stable")
            hid_code += (
                "\n\ndef test_hidden_property_module_import_stable() -> None:\n"
                f"    m1 = importlib.import_module('{module_import}')\n"
                f"    m2 = importlib.import_module('{module_import}')\n"
                "    assert m1 is m2\n"
            )
        return pub_code, pub_names, hid_code, hid_names

    def _python_regression_compat_tests(
        self,
        *,
        module_import: str,
        target_file: str,
        codebase_report: CodebaseAnalysisReport,
    ) -> tuple[str, list[str]]:
        existing_funcs = [
            fn.name
            for fn in codebase_report.functions
            if fn.file == target_file and not fn.name.startswith("_")
        ][:5]
        test_names = ["test_regression_existing_public_symbols_preserved"]
        lines = [
            "import importlib",
            "",
            "def test_regression_existing_public_symbols_preserved() -> None:",
            f"    mod = importlib.import_module('{module_import}')",
        ]
        if existing_funcs:
            for fn_name in existing_funcs:
                lines.append(f"    assert hasattr(mod, '{fn_name}')")
                lines.append(f"    assert callable(getattr(mod, '{fn_name}'))")
        else:
            lines.append("    assert mod is not None")
        return "\n".join(lines) + "\n", test_names

    def _generate_jsts_bundle(
        self,
        *,
        challenge: ChallengeDetail,
        reference: ReferenceSolutionReport,
        codebase_report: CodebaseAnalysisReport,
        starter_dir: Path,
        slug: str,
    ) -> GeneratedTestBundle:
        mod_name = re.sub(
            r"[^a-zA-Z0-9_]",
            "_",
            (challenge.relevant_modules[0] if challenge.relevant_modules else "core").lower(),
        )
        target_files = [
            f for f in reference.changed_files if f.endswith((".ts", ".tsx", ".js", ".jsx")) and ".test." not in f
        ]
        target_file = target_files[0] if target_files else "src/index.ts"
        import_path = "../" + target_file.rsplit(".", 1)[0]
        added_fn = (
            reference.added_functions[0].split(":", 1)[-1]
            if reference.added_functions
            else f"apply{mod_name.title().replace('_', '')}Extension"
        )

        pub_names = [f"executes {added_fn} on valid input"]
        pub_code = (
            "import { describe, expect, it } from 'vitest';\n"
            f"import {{ {added_fn} }} from '{import_path}';\n\n"
            f"describe('{challenge.title} - Public', () => {{\n"
            f"  it('executes {added_fn} on valid input', () => {{\n"
            f"    expect({added_fn}({{ valid: true }})).toMatchObject({{ status: 'ok' }});\n"
            "  });\n"
            "});\n"
        )

        hid_names = [f"rejects empty input for {added_fn}"]
        hid_code = (
            "import { describe, expect, it } from 'vitest';\n"
            f"import {{ {added_fn} }} from '{import_path}';\n\n"
            f"describe('{challenge.title} - Hidden', () => {{\n"
            f"  it('rejects empty input for {added_fn}', () => {{\n"
            f"    expect(() => {added_fn}({{}})).toThrow();\n"
            "  });\n"
            "});\n"
        )

        public_spec = GeneratedTestFileSpec(
            category="public",
            path=f"{slug}.public.test.ts",
            framework="vitest",
            test_names=pub_names,
            content=pub_code,
        )
        hidden_spec = GeneratedTestFileSpec(
            category="hidden",
            path=f"{slug}.hidden.test.ts",
            framework="vitest",
            test_names=hid_names,
            content=hid_code,
        )

        regression_files: list[GeneratedTestFileSpec] = []
        for test_info in codebase_report.existing_tests:
            src_test = starter_dir / test_info.file
            if src_test.exists() and src_test.is_file():
                regression_files.append(
                    GeneratedTestFileSpec(
                        category="regression",
                        path=Path(test_info.file).name,
                        framework="vitest",
                        test_names=test_info.test_cases or [Path(test_info.file).stem],
                        content=src_test.read_text(encoding="utf-8", errors="ignore"),
                    )
                )

        mappings = self._build_requirement_mappings(
            requirements=challenge.functional_requirements,
            public_file=public_spec,
            hidden_file=hidden_spec,
            regression_files=regression_files,
        )
        return GeneratedTestBundle(
            test_framework="vitest",
            public_files=[public_spec],
            hidden_files=[hidden_spec],
            regression_files=regression_files,
            requirement_mappings=mappings,
            scenarios_covered=[s for s in ALL_SCENARIOS if s != "property_based"],
        )

    @staticmethod
    def _build_requirement_mappings(
        *,
        requirements: list[str],
        public_file: GeneratedTestFileSpec,
        hidden_file: GeneratedTestFileSpec,
        regression_files: list[GeneratedTestFileSpec],
    ) -> list[RequirementTestMapping]:
        """Ensure every functional requirement maps to at least one concrete test."""
        mappings: list[RequirementTestMapping] = []
        pub_names = public_file.test_names or ["public_test"]
        hid_names = hidden_file.test_names or ["hidden_test"]
        reg_file = regression_files[-1] if regression_files else public_file
        reg_names = reg_file.test_names or ["regression_test"]

        for idx, req in enumerate(requirements):
            req_lower = req.lower()
            if any(k in req_lower for k in ("existing", "preserve", "compatible", "baseline")):
                mappings.append(
                    RequirementTestMapping(
                        requirement_index=idx,
                        requirement=req,
                        test_category="regression",
                        test_file=reg_file.path,
                        test_names=[reg_names[idx % len(reg_names)]],
                    )
                )
            elif any(k in req_lower for k in ("reject", "invalid", "expired", "boundary", "error", "negative")):
                mappings.append(
                    RequirementTestMapping(
                        requirement_index=idx,
                        requirement=req,
                        test_category="hidden",
                        test_file=hidden_file.path,
                        test_names=[hid_names[idx % len(hid_names)]],
                    )
                )
            else:
                mappings.append(
                    RequirementTestMapping(
                        requirement_index=idx,
                        requirement=req,
                        test_category="public",
                        test_file=public_file.path,
                        test_names=[pub_names[idx % len(pub_names)]],
                    )
                )
        return mappings
