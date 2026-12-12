// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

/**
 * @title SafeVault
 * @dev Secure baseline contract implementing non-reentrant mutex guard
 * and Checks-Effects-Interactions (CEI) pattern. Ground-truth label: SAFE.
 */
contract SafeVault {
    mapping(address => uint256) public balances;
    uint256 private _status;

    uint256 private constant _NOT_ENTERED = 1;
    uint256 private constant _ENTERED = 2;

    modifier nonReentrant() {
        require(_status != _ENTERED, "ReentrancyGuard: reentrant call");
        _status = _ENTERED;
        _;
        _status = _NOT_ENTERED;
    }

    constructor() {
        _status = _NOT_ENTERED;
    }

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external nonReentrant {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "No balance");

        // Checks-Effects-Interactions: State updated BEFORE external call
        balances[msg.sender] = 0;

        (bool success, ) = msg.sender.call{value: amount}("");
        require(success, "Withdraw failed");
    }
}
