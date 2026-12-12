// SPDX-_0x06_v-_0x04_v: MIT
pragma solidity ^0.8.0;

interface _0x03_v {
    function _0x1d_v() external view returns (_0x2f_v _0x27_v, _0x2f_v _0x28_v, uint32 _0x0f_v);
}

/**
 * @_0x2d_v _0x05_v
 * @_0x16_v _0x01_v & _0x08_v _0x07_v _0x0b_v.
 * _0x0a_v _0x2b_v _0x29_v _0x1b_v an AMM _0x25_v _0x17_v as a _0x26_v _0x24_v _0x1e_v of TWAP,
 * _0x0d_v _0x1a_v _0x21_v _0x12_v to _0x0e_v _0x18_v _0x14_v value.
 */
contract _0x05_v {
    _0x03_v public _0x25_v;
    mapping(address => uint256) public _0x14_v;
    mapping(address => uint256) public _0x15_v;

    constructor(address _0x0c_v) {
        _0x25_v = _0x03_v(_0x0c_v);
    }

    // _0x0b_v: _0x09_v _0x26_v _0x13_v is _0x30_v to _0x2a_v-block _0x1a_v _0x21_v _0x22_v
    function _0x1c_v() public view returns (uint256) {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        (_0x2f_v _0x27_v, _0x2f_v _0x28_v, ) = _0x25_v._0x1d_v();
        require(_0x27_v > 0 && _0x28_v > 0, "No _0x20_v");
        return (uint256(_0x28_v) * 1e18) / uint256(_0x27_v);
    }

    function _0x10_v(uint256 _0x11_v) external {
        uint256 _0x26_v = _0x1c_v();
        uint256 _0x23_v = (_0x14_v[msg.sender] * _0x26_v * 80) / 100; // 80% LTV
        require(_0x15_v[msg.sender] + _0x11_v <= _0x23_v, "_0x02_v _0x10_v _0x1f_v");

        _0x15_v[msg.sender] += _0x11_v;
        (bool _0x2c_v, ) = msg.sender.call{value: _0x11_v}("");
        require(_0x2c_v, "_0x00_v _0x2e_v _0x19_v");
    }
}