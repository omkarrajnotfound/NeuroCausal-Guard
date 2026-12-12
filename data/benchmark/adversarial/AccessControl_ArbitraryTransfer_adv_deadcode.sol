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

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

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