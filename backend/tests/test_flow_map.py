from __future__ import annotations

import unittest

from app.services.repository_map import build_repository_map


def edge_set(result) -> set[tuple[str, str, str]]:
    return {(e.source, e.target, e.kind) for e in result.edges}


class FlowMapTests(unittest.TestCase):
    def test_python_absolute_and_relative_imports_resolve(self) -> None:
        paths = [
            "backend/app/main.py",
            "backend/app/api/routes.py",
            "backend/app/services/llm_service.py",
            "backend/app/services/helper.py",
            "backend/app/schemas/ask.py",
        ]
        contents = {
            "backend/app/main.py": (
                "from app.api.routes import router\n"
                "from app.services import llm_service\n"
                "import os\n"
            ),
            "backend/app/api/routes.py": (
                "from app.schemas.ask import AskRequest\n"
                "from ..services.llm_service import LLMService\n"
            ),
            "backend/app/services/llm_service.py": (
                "from openai import AsyncOpenAI\nfrom .helper import clean\n"
            ),
            "backend/app/services/helper.py": "def clean():\n    pass\n",
            "backend/app/schemas/ask.py": "class AskRequest:\n    pass\n",
        }
        result = build_repository_map("repo", paths, contents)
        edges = edge_set(result)
        self.assertIn(
            ("backend/app/main.py", "backend/app/api/routes.py", "import"), edges
        )
        self.assertIn(
            ("backend/app/main.py", "backend/app/services/llm_service.py", "import"),
            edges,
        )
        self.assertIn(
            ("backend/app/api/routes.py", "backend/app/schemas/ask.py", "schema"),
            edges,
        )
        self.assertIn(
            (
                "backend/app/api/routes.py",
                "backend/app/services/llm_service.py",
                "import",
            ),
            edges,
        )
        self.assertIn(
            ("backend/app/services/llm_service.py", "backend/app/services/helper.py", "import"),
            edges,
        )
        # External LLM node from real client evidence.
        self.assertIn(
            ("backend/app/services/llm_service.py", "external:llm", "external"), edges
        )
        self.assertTrue(any(n.id == "external:github" for n in result.nodes))
        self.assertTrue(result.groups)

    def test_typescript_imports_and_api_call_edges(self) -> None:
        paths = [
            "index.html",
            "src/main.tsx",
            "src/App.tsx",
            "src/styles.css",
            "src/components/index.tsx",
            "backend/app/main.py",
            "backend/app/api/routes.py",
        ]
        contents = {
            "index.html": '<script type="module" src="/src/main.tsx"></script>',
            "src/main.tsx": "import App from './App'\nimport './styles.css'\n",
            "src/App.tsx": (
                "import { Panel } from './components'\n"
                "fetch(`/repositories/${id}/map`)\n"
                "fetch(`/repositories/${id}/${isAsk ? 'ask' : 'review'}`)\n"
            ),
            "src/styles.css": "body { margin: 0; }",
            "src/components/index.tsx": "export const Panel = () => null\n",
            "backend/app/main.py": (
                '@app.get("/repositories/{repository_id}/map")\n'
                "def get_map():\n    pass\n"
            ),
            "backend/app/api/routes.py": (
                '@router.post("/repositories/{repository_id}/ask")\n'
                "def ask():\n    pass\n"
                '@router.post("/repositories/{repository_id}/review")\n'
                "def review():\n    pass\n"
            ),
        }
        result = build_repository_map("repo", paths, contents)
        edges = edge_set(result)
        self.assertIn(("index.html", "src/main.tsx", "import"), edges)
        self.assertIn(("src/main.tsx", "src/App.tsx", "import"), edges)
        self.assertIn(("src/main.tsx", "src/styles.css", "import"), edges)
        self.assertIn(("src/App.tsx", "src/components/index.tsx", "import"), edges)
        self.assertIn(("src/App.tsx", "backend/app/main.py", "api"), edges)
        self.assertIn(("src/App.tsx", "backend/app/api/routes.py", "api"), edges)

    def test_test_files_make_dashed_test_edges(self) -> None:
        paths = ["backend/app/main.py", "backend/tests/test_api.py"]
        contents = {
            "backend/app/main.py": "app = object()\n",
            "backend/tests/test_api.py": "from app.main import app\n",
        }
        result = build_repository_map("repo", paths, contents)
        self.assertIn(
            ("backend/tests/test_api.py", "backend/app/main.py", "tests"),
            edge_set(result),
        )

    def test_aggregation_caps_nodes_and_removes_self_edges(self) -> None:
        paths = ["src/App.tsx"] + [
            f"data/records/record_{i}.json" for i in range(200)
        ] + [f"backend/tests/test_{i}.py" for i in range(30)]
        contents = {"src/App.tsx": "export default function App() {}\n"}
        result = build_repository_map("repo", paths, contents)
        self.assertLessEqual(len(result.nodes), 120)
        node_ids = {n.id for n in result.nodes}
        for edge in result.edges:
            self.assertNotEqual(edge.source, edge.target)
            self.assertIn(edge.source, node_ids)
            self.assertIn(edge.target, node_ids)
        self.assertTrue(any(n.id.startswith("group:") for n in result.nodes))

    def test_no_contents_still_returns_nodes_and_groups(self) -> None:
        result = build_repository_map("repo", ["README.md", "src/main.py"])
        self.assertTrue(result.nodes)
        self.assertTrue(result.groups)
        self.assertEqual(result.summary.total_files, 2)


if __name__ == "__main__":
    unittest.main()
