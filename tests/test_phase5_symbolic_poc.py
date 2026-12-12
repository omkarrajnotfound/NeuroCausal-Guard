"""
Unit tests for Phase 5: SMT Path-Guided Verification & Automated Foundry Exploit PoC Synthesis.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src")))

from symbolic_verifier.smt_constraint_extractor import SMTExploitVerifier
from symbolic_verifier.poc_synthesizer import FoundryPoCSynthesizer


def test_phase5_symbolic_and_poc_generation():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    poc_dir = os.path.join(base_dir, "poc_exploits")

    print("\n--- Phase 5: SMT Constraint Solving & Exploit Feasibility ---")

    # 1. Reentrancy Verification
    res_vuln_reentrancy = SMTExploitVerifier.verify_reentrancy("SimpleDAO", has_mutex=False, has_cei=False)
    res_safe_mutex = SMTExploitVerifier.verify_reentrancy("SafeVault_Mutex", has_mutex=True, has_cei=False)
    res_safe_cei = SMTExploitVerifier.verify_reentrancy("SafeVault_CEI", has_mutex=False, has_cei=True)

    print(f"Vulnerable SimpleDAO:     Feasible={res_vuln_reentrancy.is_feasible} | Trace={res_vuln_reentrancy.proof_trace}")
    print(f"Protected SafeVault Mutex: Feasible={res_safe_mutex.is_feasible} | Trace={res_safe_mutex.proof_trace}")
    print(f"Protected SafeVault CEI:   Feasible={res_safe_cei.is_feasible} | Trace={res_safe_cei.proof_trace}")

    assert res_vuln_reentrancy.is_feasible is True, "Vulnerable contract must be proven SAT"
    assert res_safe_mutex.is_feasible is False, "Mutex protected contract must be proven UNSAT (Zero False Positive)"
    assert res_safe_cei.is_feasible is False, "CEI protected contract must be proven UNSAT (Zero False Positive)"

    # 2. Access Control Verification
    res_vuln_ac = SMTExploitVerifier.verify_access_control("AccessControlVault", has_auth_check=False)
    res_safe_ac = SMTExploitVerifier.verify_access_control("ProtectedVault", has_auth_check=True)

    print(f"Vulnerable AccessControl: Feasible={res_vuln_ac.is_feasible} | Trace={res_vuln_ac.proof_trace}")
    print(f"Protected AccessControl:  Feasible={res_safe_ac.is_feasible} | Trace={res_safe_ac.proof_trace}")

    assert res_vuln_ac.is_feasible is True
    assert res_safe_ac.is_feasible is False

    # 3. Oracle Manipulation Verification
    res_vuln_oracle = SMTExploitVerifier.verify_oracle_manipulation("LendingProtocol", uses_twap=False)
    res_safe_oracle = SMTExploitVerifier.verify_oracle_manipulation("ProtectedLending", uses_twap=True)

    print(f"Vulnerable Spot Oracle:   Feasible={res_vuln_oracle.is_feasible} | Trace={res_vuln_oracle.proof_trace}")
    print(f"Protected TWAP Oracle:    Feasible={res_safe_oracle.is_feasible} | Trace={res_safe_oracle.proof_trace}")

    assert res_vuln_oracle.is_feasible is True
    assert res_safe_oracle.is_feasible is False

    # 4. Automated Foundry PoC Generation
    print("\n--- Phase 5: Automated Foundry Exploit PoC Synthesis ---")
    reentrancy_poc_path = os.path.join(poc_dir, "Reentrancy_Exploit.t.sol")
    ac_poc_path = os.path.join(poc_dir, "AccessControl_Exploit.t.sol")

    poc_reentrancy = FoundryPoCSynthesizer.synthesize_reentrancy_poc(res_vuln_reentrancy, reentrancy_poc_path)
    poc_ac = FoundryPoCSynthesizer.synthesize_access_control_poc(res_vuln_ac, ac_poc_path)

    assert os.path.exists(reentrancy_poc_path), f"PoC file {reentrancy_poc_path} not found"
    assert os.path.exists(ac_poc_path), f"PoC file {ac_poc_path} not found"

    print(f"Generated Reentrancy PoC: {reentrancy_poc_path} ({len(poc_reentrancy)} bytes)")
    print(f"Generated AccessControl PoC: {ac_poc_path} ({len(poc_ac)} bytes)")

    print("\nSUCCESS: Phase 5 SMT Verification and Foundry Exploit PoC Generation fully verified!")


if __name__ == "__main__":
    test_phase5_symbolic_and_poc_generation()
