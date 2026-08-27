import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fleet


class FleetTests(unittest.TestCase):
    def test_load_dotenv_ignores_comments_and_quotes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / ".env"
            path.write_text("# comment\nA=one\nB=\"two\"\n", encoding="utf-8")
            self.assertEqual(fleet.load_dotenv(path), {"A": "one", "B": "two"})

    def test_select_skips_sleeping_elastic_worker(self):
        configured = fleet.Fleet()
        statuses = {
            "mac-mini": False,
            "mbp-tom": False,
            "mbp-glite": True,
        }

        def status(node):
            return fleet.NodeStatus(node.name, node.role, node.required, statuses[node.name], "test", 0)

        with patch.object(configured, "status", side_effect=status):
            selected = configured.select("elastic-worker", None)
        self.assertEqual(selected.name, "mbp-glite")

    def test_run_parser_keeps_command_after_separator(self):
        args = fleet.build_parser().parse_args(["run", "--node", "mac-studio", "--", "uname", "-a"])
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        self.assertEqual(command, ["uname", "-a"])

    def test_select_all_excludes_sleeping_worker(self):
        configured = fleet.Fleet()
        statuses = {"mac-mini": False, "mbp-tom": True, "mbp-glite": False}

        def status(node):
            return fleet.NodeStatus(node.name, node.role, node.required, statuses[node.name], "test", 0)

        with patch.object(configured, "status", side_effect=status):
            selected = configured.select_all("elastic-worker", None)
        self.assertEqual([node.name for node in selected], ["mbp-tom"])


if __name__ == "__main__":
    unittest.main()