"""Tree-sitter AST parser for JavaScript and TypeScript files."""

from pathlib import Path

import tree_sitter
import tree_sitter_javascript
import tree_sitter_typescript

from app.schemas.codebase_analysis import (
    ApiEndpointInfo,
    DatabaseModelInfo,
    ExtractedClass,
    ExtractedFunction,
)
from app.services.parsers.base import ParsedFileResult, ParsedImport, SourceParser

JS_LANGUAGE = tree_sitter.Language(tree_sitter_javascript.language())
TS_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_typescript())
TSX_LANGUAGE = tree_sitter.Language(tree_sitter_typescript.language_tsx())

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
TEST_CALL_NAMES = {"it", "test"}


class JsTsSourceParser(SourceParser):
    """Parse JS/JSX/TS/TSX files using tree-sitter grammars."""

    def __init__(self) -> None:
        self._parsers = {
            ".js": tree_sitter.Parser(JS_LANGUAGE),
            ".jsx": tree_sitter.Parser(JS_LANGUAGE),
            ".mjs": tree_sitter.Parser(JS_LANGUAGE),
            ".cjs": tree_sitter.Parser(JS_LANGUAGE),
            ".ts": tree_sitter.Parser(TS_LANGUAGE),
            ".mts": tree_sitter.Parser(TS_LANGUAGE),
            ".cts": tree_sitter.Parser(TS_LANGUAGE),
            ".tsx": tree_sitter.Parser(TSX_LANGUAGE),
        }

    def parse(self, file_path: Path, rel_path: str, content: str) -> ParsedFileResult:
        result = ParsedFileResult()
        parser = self._parsers.get(file_path.suffix.lower())
        if parser is None:
            return result

        source_bytes = content.encode("utf-8", errors="ignore")
        tree = parser.parse(source_bytes)
        self._walk_node(tree.root_node, source_bytes, rel_path, result)
        return result

    def _node_text(self, node: tree_sitter.Node | None, source_bytes: bytes) -> str:
        if node is None:
            return ""
        return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="ignore")

    def _strip_quotes(self, text: str) -> str:
        if len(text) >= 2 and text[0] in {"'", '"', "`"} and text[-1] == text[0]:
            return text[1:-1]
        return text

    def _walk_node(
        self,
        node: tree_sitter.Node,
        source_bytes: bytes,
        rel_path: str,
        result: ParsedFileResult,
    ) -> None:
        ntype = node.type

        if ntype == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node is not None:
                mod = self._strip_quotes(self._node_text(source_node, source_bytes))
                if mod:
                    result.imports.append(ParsedImport(module=mod))

        elif ntype == "function_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                fn_name = self._node_text(name_node, source_bytes)
                is_async = self._node_text(node, source_bytes).lstrip().startswith("async ")
                result.functions.append(
                    ExtractedFunction(
                        name=fn_name,
                        file=rel_path,
                        line=node.start_point.row + 1,
                        is_async=is_async,
                    )
                )

        elif ntype in {"lexical_declaration", "variable_declaration"}:
            self._inspect_variable_declaration(node, source_bytes, rel_path, result)

        elif ntype in {"class_declaration", "abstract_class_declaration"}:
            self._inspect_class_declaration(node, source_bytes, rel_path, result)

        elif ntype == "interface_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is not None:
                result.classes.append(
                    ExtractedClass(
                        name=self._node_text(name_node, source_bytes),
                        file=rel_path,
                        line=node.start_point.row + 1,
                        bases=["interface"],
                    )
                )

        elif ntype == "call_expression":
            self._inspect_call_expression(node, source_bytes, rel_path, result)

        for child in node.children:
            self._walk_node(child, source_bytes, rel_path, result)

    def _inspect_variable_declaration(
        self,
        node: tree_sitter.Node,
        source_bytes: bytes,
        rel_path: str,
        result: ParsedFileResult,
    ) -> None:
        for child in node.children:
            if child.type != "variable_declarator":
                continue
            name_node = child.child_by_field_name("name")
            value_node = child.child_by_field_name("value")
            if name_node is None or value_node is None:
                continue

            var_name = self._node_text(name_node, source_bytes)
            if value_node.type in {"arrow_function", "function_expression"}:
                is_async = self._node_text(value_node, source_bytes).lstrip().startswith("async ")
                result.functions.append(
                    ExtractedFunction(
                        name=var_name,
                        file=rel_path,
                        line=child.start_point.row + 1,
                        is_async=is_async,
                    )
                )
            elif value_node.type == "new_expression":
                ctor = self._node_text(value_node.child_by_field_name("constructor"), source_bytes)
                if ctor.endswith("Schema"):
                    result.models.append(
                        DatabaseModelInfo(
                            name=var_name,
                            file=rel_path,
                            line=child.start_point.row + 1,
                            orm="Mongoose",
                            bases=[ctor],
                        )
                    )

    def _inspect_class_declaration(
        self,
        node: tree_sitter.Node,
        source_bytes: bytes,
        rel_path: str,
        result: ParsedFileResult,
    ) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        cls_name = self._node_text(name_node, source_bytes)
        bases: list[str] = []
        methods: list[str] = []

        decorators = self._preceding_decorators(node, source_bytes)
        controller_prefix = ""
        is_entity = False
        for dec in decorators:
            if dec.startswith("@Entity"):
                is_entity = True
            elif dec.startswith("@Controller"):
                controller_prefix = self._extract_first_string_arg(dec)

        for child in node.children:
            if child.type == "class_heritage":
                heritage_text = self._node_text(child, source_bytes)
                cleaned = heritage_text.replace("extends", "").replace("implements", "").strip()
                if cleaned:
                    bases.extend([part.strip() for part in cleaned.split(",") if part.strip()])
            elif child.type == "class_body":
                for body_item in child.children:
                    if body_item.type == "method_definition":
                        m_name_node = body_item.child_by_field_name("name")
                        if m_name_node is not None:
                            m_name = self._node_text(m_name_node, source_bytes)
                            methods.append(m_name)
                            m_decs = self._preceding_decorators(body_item, source_bytes)
                            for dec in m_decs:
                                for method in HTTP_METHODS:
                                    if dec.lower().startswith(f"@{method}("):
                                        sub_path = self._extract_first_string_arg(dec) or "/"
                                        full_path = self._join_paths(controller_prefix, sub_path)
                                        result.endpoints.append(
                                            ApiEndpointInfo(
                                                method=method.upper(),
                                                path=full_path,
                                                handler=f"{cls_name}.{m_name}",
                                                file=rel_path,
                                                line=body_item.start_point.row + 1,
                                                framework="NestJS",
                                            )
                                        )

        result.classes.append(
            ExtractedClass(
                name=cls_name,
                file=rel_path,
                line=node.start_point.row + 1,
                bases=bases,
                methods=methods,
            )
        )

        if is_entity:
            result.models.append(
                DatabaseModelInfo(
                    name=cls_name,
                    file=rel_path,
                    line=node.start_point.row + 1,
                    orm="TypeORM",
                    bases=bases,
                )
            )

    def _inspect_call_expression(
        self,
        node: tree_sitter.Node,
        source_bytes: bytes,
        rel_path: str,
        result: ParsedFileResult,
    ) -> None:
        func_node = node.child_by_field_name("function")
        args_node = node.child_by_field_name("arguments")
        if func_node is None or args_node is None:
            return

        func_text = self._node_text(func_node, source_bytes)
        args = [c for c in args_node.children if c.type not in {"(", ")", ","}]

        # CommonJS require("...") or dynamic import("...")
        if func_text in {"require", "import"} and args:
            mod = self._strip_quotes(self._node_text(args[0], source_bytes))
            if mod:
                result.imports.append(ParsedImport(module=mod))
            return

        # Test cases: it("...", ...) or test("...", ...)
        if func_text in TEST_CALL_NAMES and args:
            label = self._strip_quotes(self._node_text(args[0], source_bytes))
            if label:
                result.test_cases.append(label)
            return

        # Express / Fastify route handlers: app.get("/users", handler)
        if func_node.type == "member_expression":
            obj_node = func_node.child_by_field_name("object")
            prop_node = func_node.child_by_field_name("property")
            if obj_node is not None and prop_node is not None:
                obj_name = self._node_text(obj_node, source_bytes).lower()
                prop_name = self._node_text(prop_node, source_bytes).lower()

                if prop_name in HTTP_METHODS and args and args[0].type == "string":
                    if any(hint in obj_name for hint in ("app", "router", "fastify", "server", "route")):
                        route_path = self._strip_quotes(self._node_text(args[0], source_bytes))
                        handler = (
                            self._node_text(args[1], source_bytes)
                            if len(args) > 1 and args[1].type == "identifier"
                            else "anonymous"
                        )
                        result.endpoints.append(
                            ApiEndpointInfo(
                                method=prop_name.upper(),
                                path=route_path,
                                handler=handler,
                                file=rel_path,
                                line=node.start_point.row + 1,
                                framework="Express/Fastify",
                            )
                        )
                elif obj_name == "sequelize" and prop_name == "define" and args:
                    model_name = self._strip_quotes(self._node_text(args[0], source_bytes))
                    if model_name:
                        result.models.append(
                            DatabaseModelInfo(
                                name=model_name,
                                file=rel_path,
                                line=node.start_point.row + 1,
                                orm="Sequelize",
                            )
                        )

    def _preceding_decorators(self, node: tree_sitter.Node, source_bytes: bytes) -> list[str]:
        decorators: list[str] = []
        for child in node.children:
            if child.type == "decorator":
                decorators.append(self._node_text(child, source_bytes))
        if node.parent and node.parent.type == "export_statement":
            for child in node.parent.children:
                if child.type == "decorator":
                    decorators.append(self._node_text(child, source_bytes))
        return decorators

    @staticmethod
    def _extract_first_string_arg(text: str) -> str:
        start = text.find("(")
        end = text.rfind(")")
        if start == -1 or end == -1 or end <= start + 1:
            return ""
        inner = text[start + 1 : end].strip()
        if len(inner) >= 2 and inner[0] in {"'", '"'} and inner[-1] == inner[0]:
            return inner[1:-1]
        return ""

    @staticmethod
    def _join_paths(prefix: str, path: str) -> str:
        if not prefix:
            return path
        return "/" + "/".join(p for p in (prefix.strip("/"), path.strip("/")) if p)
