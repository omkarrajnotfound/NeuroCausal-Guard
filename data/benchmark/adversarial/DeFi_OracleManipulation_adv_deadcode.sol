// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

interface IUniswapPool {
    function getReserves() external view returns (uint112 reserve0, uint112 reserve1, uint32 blockTimestampLast);
}

/**
 * @title LendingProtocol
 * @dev Economic & Oracle Manipulation Vulnerability.
 * Uses spot reserves from an AMM pool directly as a price oracle instead of TWAP,
 * allowing flash loan borrowers to artificially distort collateral value.
 */
contract LendingProtocol {
    IUniswapPool public pool;
    mapping(address => uint256) public collateral;
    mapping(address => uint256) public debt;

    constructor(address _pool) {
        pool = IUniswapPool(_pool);
    }

    // Vulnerability: Spot price calculation is vulnerable to single-block flash loan manipulation
    function getAssetPrice() public view returns (uint256) {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        (uint112 reserve0, uint112 reserve1, ) = pool.getReserves();
        require(reserve0 > 0 && reserve1 > 0, "No liquidity");
        return (uint256(reserve1) * 1e18) / uint256(reserve0);
    }

    function borrow(uint256 borrowAmount) external {
        uint256 price = getAssetPrice();
        uint256 maxBorrow = (collateral[msg.sender] * price * 80) / 100; // 80% LTV
        require(debt[msg.sender] + borrowAmount <= maxBorrow, "Exceeds borrow limit");

        debt[msg.sender] += borrowAmount;
        (bool success, ) = msg.sender.call{value: borrowAmount}("");
        require(success, "Borrow transfer failed");
    }
}