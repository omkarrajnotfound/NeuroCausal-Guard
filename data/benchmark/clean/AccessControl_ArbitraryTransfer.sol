// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title AccessControlVault
 * @dev Missing Access Control Vulnerability.
 * The critical sink setOwner / emergencyWithdraw lacks the onlyOwner modifier or caller verification.
 */
contract AccessControlVault {
    address public owner;
    mapping(address => uint256) public balances;

    event OwnerUpdated(address indexed newOwner);

    constructor() {
        owner = msg.sender;
    }

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    // Vulnerability: Missing access control modifier allows anyone to become owner
    function changeOwner(address newOwner) external {
        require(newOwner != address(0), "Invalid address");
        owner = newOwner;
        emit OwnerUpdated(newOwner);
    }

    function emergencyWithdraw() external {
        require(msg.sender == owner, "Unauthorized");
        (bool success, ) = msg.sender.call{value: address(this).balance}("");
        require(success, "Withdraw failed");
    }
}
