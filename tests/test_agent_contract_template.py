"""
External Agent Integration Contract Template (Tier 2).

Skipped cleanly in a fresh clone of the public kit because this repository does
not ship an operational `agent.py`. Set `TDS_AGENT_MODULE` to your custom module
after following `BUILD.md` to verify contract compatibility.
"""

import importlib
import os
import unittest


AGENT_MODULE = os.environ.get("TDS_AGENT_MODULE", "").strip()


@unittest.skipUnless(AGENT_MODULE, "External agent runtime required (set TDS_AGENT_MODULE to run Tier 2 contract checks)")
class TestExternalAgentContract(unittest.TestCase):
    def test_agent_exports_required_entrypoints(self):
        mod = importlib.import_module(AGENT_MODULE)
        self.assertTrue(hasattr(mod, "run_agent"), "Agent module must expose async run_agent(...)")
        self.assertTrue(hasattr(mod, "process_task"), "Agent module must expose process_task(...)")


if __name__ == "__main__":
    unittest.main(verbosity=2)
