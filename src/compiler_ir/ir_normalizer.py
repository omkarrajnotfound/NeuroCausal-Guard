"""
SlithIR / SSA Intermediate Representation (IR) Normalizer
Translates Solidity statements into canonical Static Single Assignment (SSA) opcodes,
stripping lexical styling, variable names, and superficial formatting.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import List, Dict, Optional, Any


class IROpcode(Enum):
    ASSIGN = "ASSIGN"
    SLOAD = "SLOAD"
    SSTORE = "SSTORE"
    BINARY_OP = "BINARY_OP"
    CALL = "CALL"
    REQUIRE = "REQUIRE"
    JUMPI = "JUMPI"
    RETURN = "RETURN"
    NOP = "NOP"


@dataclass
class SSAInstruction:
    inst_id: str
    opcode: IROpcode
    dest: Optional[str]
    operands: List[str]
    source_line: int
    raw_statement: str
    is_source: bool = False
    is_sink: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "inst_id": self.inst_id,
            "opcode": self.opcode.value,
            "dest": self.dest,
            "operands": self.operands,
            "source_line": self.source_line,
            "raw_statement": self.raw_statement,
            "is_source": self.is_source,
            "is_sink": self.is_sink
        }


class IRNormalizer:
    """Compiles Solidity code lines into canonical SSA form with standardized registers."""

    def __init__(self):
        self.reg_counter = 0
        self.state_var_counter = 0
        self.state_var_map: Dict[str, str] = {}
        self.local_var_map: Dict[str, str] = {}

    def _get_ssa_reg(self) -> str:
        self.reg_counter += 1
        return f"TMP_{self.reg_counter}"

    def _canonicalize_ident(self, ident: str, is_state_var: bool = False) -> str:
        if ident in {"msg.sender", "tx.origin", "msg.value", "block.timestamp", "block.number"}:
            return ident
        if is_state_var:
            if ident not in self.state_var_map:
                self.state_var_counter += 1
                self.state_var_map[ident] = f"STATE_VAR_{self.state_var_counter}"
            return self.state_var_map[ident]
        else:
            if ident not in self.local_var_map:
                self.local_var_map[ident] = self._get_ssa_reg()
            return self.local_var_map[ident]

    def normalize(self, solidity_code: str) -> List[SSAInstruction]:
        instructions: List[SSAInstruction] = []
        lines = solidity_code.splitlines()
        inst_idx = 0

        # Pass 1: detect state variables
        for line in lines:
            line_str = line.strip()
            if any(t in line_str for t in ["mapping", "address public", "uint256 public", "address private", "uint256 private"]):
                m = re.search(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s*;", line_str)
                if m and m.group(1) not in {"public", "private", "uint256", "address"}:
                    self._canonicalize_ident(m.group(1), is_state_var=True)

        # Pass 2: generate SSA instructions
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            # Skip empty, comments, or pure declarations/headers
            if not line or line.startswith("//") or line.startswith("/*") or line.startswith("*") or line.startswith("pragma") or line.startswith("contract") or line.startswith("event"):
                continue
            if line.startswith("mapping(") or (line.endswith(";") and any(line.startswith(t) for t in ["address public", "uint256 public", "address private", "uint256 private"])):
                continue

            inst_idx += 1
            inst_id = f"INST_{inst_idx:04d}"
            has_source = any(s in line for s in ["msg.sender", "msg.value", "tx.origin", "getReserves", "calldata"])

            # 1. Require statement
            if line.startswith("require(") or "require(" in line:
                m = re.search(r"require\((.*)\);?", line)
                cond = m.group(1).split(",")[0].strip() if m else "cond"
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.REQUIRE,
                    dest=None,
                    operands=[cond],
                    source_line=line_no,
                    raw_statement=line,
                    is_source=has_source
                ))

            # 2. External Call with value (Critical Security Sink)
            elif ".call{value:" in line or ".call{" in line:
                dest_reg = self._get_ssa_reg()
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.CALL,
                    dest=dest_reg,
                    operands=["msg.sender", "value_operand"],
                    source_line=line_no,
                    raw_statement=line,
                    is_source=has_source,
                    is_sink=True
                ))

            # 3. State variable write / SSTORE (LHS write, e.g., balances[msg.sender] = ... or +=)
            elif any(line.startswith(f"{v}[") or line.startswith(f"{v} =") or f"{v} +=" in line or f"{v} -=" in line for v in self.state_var_map):
                matched_var = next(c for o, c in self.state_var_map.items() if o in line)
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.SSTORE,
                    dest=matched_var,
                    operands=["val_operand"],
                    source_line=line_no,
                    raw_statement=line,
                    is_source=has_source,
                    is_sink=True
                ))

            # 4. State variable read / SLOAD (e.g. uint bal = balances[msg.sender])
            elif any(var in line for var in self.state_var_map):
                matched_var = next(c for o, c in self.state_var_map.items() if o in line)
                dest_reg = self._get_ssa_reg()
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.SLOAD,
                    dest=dest_reg,
                    operands=[matched_var],
                    source_line=line_no,
                    raw_statement=line,
                    is_source=has_source
                ))

            # 5. Opaque Predicates / Dead code conditionals
            elif line.startswith("if (") or "if (" in line:
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.JUMPI,
                    dest=None,
                    operands=["cond_eval"],
                    source_line=line_no,
                    raw_statement=line
                ))

            # 6. Fallback assignment / arithmetic
            elif "=" in line and not line.startswith("require"):
                dest_reg = self._get_ssa_reg()
                instructions.append(SSAInstruction(
                    inst_id=inst_id,
                    opcode=IROpcode.ASSIGN,
                    dest=dest_reg,
                    operands=["msg.sender" if has_source else "operand"],
                    source_line=line_no,
                    raw_statement=line,
                    is_source=has_source
                ))

        return instructions
