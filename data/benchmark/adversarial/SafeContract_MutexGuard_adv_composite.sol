// SPDX-_0x05_v-_0x03_v: MIT
pragma solidity ^0.8.0;

/**
 * @_0x1d_v _0x07_v
 * @_0x12_v _0x08_v _0x10_v contract _0x15_v _0x18_v-_0x1b_v _0x17_v _0x14_v
 * _0x0d_v _0x00_v-_0x01_v-_0x04_v (CEI) _0x1a_v. _0x02_v-_0x1e_v _0x16_v: SAFE.
 */
contract _0x07_v {
    mapping(address => uint256) public _0x0f_v;
    uint256 private _0x0b_v;

    uint256 private constant _NOT_ENTERED = 1;
    uint256 private constant _ENTERED = 2;

    modifier _0x19_v() {
        require(_0x0b_v != _ENTERED, "_0x06_v: _0x1b_v call");
        _0x0b_v = _ENTERED;
        _;
        _0x0b_v = _NOT_ENTERED;
    }

    constructor() {
        _0x0b_v = _NOT_ENTERED;
    }

    function _0x11_v() external payable {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        _0x0f_v[msg.sender] += msg.value;
    }

    function _0x20_v() external _0x19_v {
        uint256 _0x0c_v = _0x0f_v[msg.sender];
        require(_0x0c_v > 0, "No _0x0e_v");

        // _0x00_v-_0x01_v-_0x04_v: _0x09_v _0x1f_v BEFORE external call
        _0x0f_v[msg.sender] = 0;

        (bool _0x1c_v, ) = msg.sender.call{value: _0x0c_v}("");
        require(_0x1c_v, "_0x0a_v _0x13_v");
    }
}