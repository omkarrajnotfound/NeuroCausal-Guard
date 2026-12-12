// SPDX-_0x07_v-_0x05_v: MIT
pragma solidity ^0.8.0;

/**
 * @_0x1c_v _0x01_v
 * @_0x13_v _0x00_v-_0x04_v _0x08_v _0x0a_v.
 * _0x09_v _0x15_v in _0x1f_v() _0x14_v _0x19_v _0x17_v _0x1d_v() _0x1e_v _0x0e_v _0x0c_v _0x18_v _0x21_v _0x10_v.
 */
contract _0x01_v {
    mapping(address => uint256) public _0x0e_v;

    function _0x12_v() external payable {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        _0x0e_v[msg.sender] += msg.value;
    }

    function _0x1d_v(address to, uint256 _0x0b_v) external {
        require(_0x0e_v[msg.sender] >= _0x0b_v, "_0x06_v _0x0d_v");
        _0x0e_v[to] += _0x0b_v;
        _0x0e_v[msg.sender] -= _0x0b_v;
    }

    function _0x20_v() external {
        uint256 _0x0d_v = _0x0e_v[msg.sender];
        require(_0x0d_v > 0, "No _0x0d_v");

        // _0x02_v call _0x16_v _0x0f_v _0x11_v _0x0d_v
        (bool _0x1b_v, ) = msg.sender.call{value: _0x0d_v}("");
        require(_0x1b_v, "_0x03_v to _0x1a_v");

        _0x0e_v[msg.sender] = 0;
    }
}