"""Python AST-based structural parser."""

import ast
from pathlib import Path

from app.schemas.codebase_analysis import (
    ApiEndpointInfo,
    DatabaseModelInfo,
    ExtractedClass,
    ExtractedFunction,
)
from app.services.parsers.base import ParsedFileResult, ParsedImport, SourceParser

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
ORM_BASE_NAMES = {
    "Base",
    "DeclarativeBase",
    "Model",
    "SQLModel",
    "Document",
    "db.Model",
    "models.Model",
}
ORM_FIELD_CALLS = {
    "Column",
    "mapped_column",
    "relationship",
    "Field",
    "CharField",
    "IntegerField",
    "TextField",
    "BooleanField",
    "DateTimeField",
    "ForeignKey",
}


class PythonSourceParser(SourceParser):
    """Parse Python source files using Python's built-in AST module."""

    def parse(self, file_path: Path, rel_path: str, content: str) -> ParsedFileResult:
        result = ParsedFileResult()
        try:
            tree = ast.parse(content, filename=rel_path)
        except SyntaxError:
            return result

        router_prefix = self._detect_router_prefix(tree)

        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result.imports.append(ParsedImport(module=alias.name))

            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                names = [alias.name for alias in node.names]
                result.imports.append(
                    ParsedImport(
                        module=mod,
                        relative_level=node.level,
                        imported_names=names,
                    )
                )

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decorators = [self._expr_name(dec) for dec in node.decorator_list]
                result.functions.append(
                    ExtractedFunction(
                        name=node.name,
                        file=rel_path,
                        line=node.lineno,
                        is_async=isinstance(node, ast.AsyncFunctionDef),
                        decorators=decorators,
                    )
                )
                if node.name.startswith("test_"):
                    result.test_cases.append(node.name)

                for dec in node.decorator_list:
                    endpoint = self._extract_decorator_endpoint(
                        dec,
                        handler_name=node.name,
                        rel_path=rel_path,
                        router_prefix=router_prefix,
                    )
                    if endpoint is not None:
                        result.endpoints.append(endpoint)

            elif isinstance(node, ast.ClassDef):
                bases = [self._expr_name(b) for b in node.bases]
                methods: list[str] = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        methods.append(item.name)
                        if node.name.startswith("Test") and item.name.startswith("test_"):
                            result.test_cases.append(f"{node.name}.{item.name}")

                result.classes.append(
                    ExtractedClass(
                        name=node.name,
                        file=rel_path,
                        line=node.lineno,
                        bases=bases,
                        methods=methods,
                    )
                )

                model = self._extract_db_model(node, bases=bases, rel_path=rel_path)
                if model is not None:
                    result.models.append(model)

        # Also catch nested imports/Django urlpatterns path(...) calls
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                django_ep = self._extract_django_path_call(node, rel_path=rel_path)
                if django_ep is not None:
                    result.endpoints.append(django_ep)

        return result

    def _detect_router_prefix(self, tree: ast.Module) -> str:
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                call_name = self._expr_name(node.value.func)
                if call_name.endswith("APIRouter") or call_name.endswith("Blueprint"):
                    for kw in node.value.keywords:
                        if kw.arg in {"prefix", "url_prefix"} and isinstance(
                            kw.value, ast.Constant
                        ) and isinstance(kw.value.value, str):
                            return kw.value.value
        return ""

    def _extract_decorator_endpoint(
        self,
        dec: ast.expr,
        *,
        handler_name: str,
        rel_path: str,
        router_prefix: str,
    ) -> ApiEndpointInfo | None:
        if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
            return None

        attr = dec.func.attr.lower()
        route_path = "/"
        if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
            route_path = dec.args[0].value
        else:
            for kw in dec.keywords:
                if kw.arg == "path" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    route_path = kw.value.value
                    break

        full_path = self._join_route_prefix(router_prefix, route_path)

        if attr in HTTP_METHODS:
            return ApiEndpointInfo(
                method=attr.upper(),
                path=full_path,
                handler=handler_name,
                file=rel_path,
                line=dec.lineno,
                framework="FastAPI/Starlette",
            )

        if attr == "route":
            methods = ["GET"]
            for kw in dec.keywords:
                if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    extracted = [
                        elt.value.upper()
                        for elt in kw.value.elts
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                    ]
                    if extracted:
                        methods = extracted
            return ApiEndpointInfo(
                method=",".join(methods),
                path=full_path,
                handler=handler_name,
                file=rel_path,
                line=dec.lineno,
                framework="Flask",
            )

        return None

    def _extract_django_path_call(
        self, node: ast.Call, *, rel_path: str
    ) -> ApiEndpointInfo | None:
        func_name = self._expr_name(node.func)
        if func_name not in {"path", "re_path"} or len(node.args) < 2:
            return None
        first = node.args[0]
        if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
            return None
        handler = self._expr_name(node.args[1]) or "view"
        route = "/" + first.value.lstrip("/")
        return ApiEndpointInfo(
            method="ANY",
            path=route,
            handler=handler,
            file=rel_path,
            line=node.lineno,
            framework="Django",
        )

    def _extract_db_model(
        self,
        node: ast.ClassDef,
        *,
        bases: list[str],
        rel_path: str,
    ) -> DatabaseModelInfo | None:
        base_match = any(
            base in ORM_BASE_NAMES or base.endswith(".Model") or base.endswith("Base")
            for base in bases
        )

        fields: list[str] = []
        has_orm_calls = False

        for item in node.body:
            target_name: str | None = None
            value_node: ast.expr | None = None

            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                target_name = item.target.id
                value_node = item.value
            elif isinstance(item, ast.Assign) and len(item.targets) == 1 and isinstance(item.targets[0], ast.Name):
                target_name = item.targets[0].id
                value_node = item.value

            if target_name and not target_name.startswith("_"):
                if isinstance(value_node, ast.Call):
                    call_name = self._expr_name(value_node.func).split(".")[-1]
                    if call_name in ORM_FIELD_CALLS:
                        has_orm_calls = True
                fields.append(target_name)

        if not base_match and not has_orm_calls:
            return None

        # Exclude Pydantic BaseModel unless it explicitly inherits SQLModel / ORM bases
        if "BaseModel" in bases and not has_orm_calls and "SQLModel" not in bases:
            return None

        orm_name = "SQLAlchemy"
        if any("models.Model" in b for b in bases):
            orm_name = "Django ORM"
        elif "SQLModel" in bases:
            orm_name = "SQLModel"

        return DatabaseModelInfo(
            name=node.name,
            file=rel_path,
            line=node.lineno,
            orm=orm_name,
            bases=bases,
            fields=fields[:25],
        )

    @staticmethod
    def _join_route_prefix(prefix: str, route: str) -> str:
        if not prefix:
            return route
        return "/" + "/".join(
            part for part in (prefix.strip("/"), route.strip("/")) if part
        )

    @staticmethod
    def _expr_name(node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parent = PythonSourceParser._expr_name(node.value)
            return f"{parent}.{node.attr}" if parent else node.attr
        if isinstance(node, ast.Call):
            return PythonSourceParser._expr_name(node.func)
        return ""
