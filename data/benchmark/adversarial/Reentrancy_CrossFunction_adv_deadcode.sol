// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title CrossFunctionReentrancy
 * @dev Cross-Function Reentrancy Vulnerability.
 * Transferring ether in withdraw() enables reentrancy into transfer() where balances are not yet cleared.
 */
contract CrossFunctionReentrancy {
    mapping(address => uint256) public balances;

    function deposit() external payable {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        balances[msg.sender] += msg.value;
    }

    function transfer(address to, uint256 amount) external {
        require(balances[msg.sender] >= amount, "Insufficient balance");
        balances[to] += amount;
        balances[msg.sender] -= amount;
    }

    function withdrawAll() external {
        uint256 balance = balances[msg.sender];
        require(balance > 0, "No balance");

        // External call executed before clearing balance
        (bool sent, ) = msg.sender.call{value: balance}("");
        require(sent, "Failed to send");

        balances[msg.sender] = 0;
    }
}