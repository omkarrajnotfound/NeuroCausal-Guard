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
