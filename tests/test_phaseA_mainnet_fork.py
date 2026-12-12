"""
Unit tests for Phase A: Mainnet Fork Test Suite & Historic Exploit Synthesis.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from mainnet_fork.fork_orchestrator import ForkPipelineRunner


def test_phaseA_mainnet_fork_synthesis():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    data_path = os.path.join(base_dir, "data", "mainnet_fork", "historic_hacks.json")
    output_dir = os.path.join(base_dir, "poc_exploits", "mainnet_fork")

    runner = ForkPipelineRunner(data_path, output_dir)
    results = runner.run()

    print("\n--- Phase A: Mainnet Fork Exploit Synthesis ---")
    print(f"Total Historic Mainnet Hacks Synthesized: {len(results)}")

    for res in results:
        print(f"  [Fork PoC] {res['name']:<18} | Block: {res['fork_block']:<8} | Loss: ${res['loss_usd']:,} | File: {os.path.basename(res['generated_poc'])}")
        assert os.path.exists(res["generated_poc"]), f"Expected fork PoC file {res['generated_poc']} does not exist"
        with open(res["generated_poc"], "r", encoding="utf-8") as f:
            content = f.read()
            assert "createSelectFork" in content, "Must contain Foundry createSelectFork cheatcode"

    assert len(results) == 3, "Expected 3 historic mainnet fork suites"
    print("\nSUCCESS: Phase A Mainnet Fork Exploit Generation fully verified!")


if __name__ == "__main__":
    test_phaseA_mainnet_fork_synthesis()
