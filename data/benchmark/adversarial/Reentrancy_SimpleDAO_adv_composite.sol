// SPDX-_0x05_v-_0x03_v: MIT
pragma solidity ^0.8.0;

/**
 * @_0x20_v _0x08_v
 * @_0x17_v _0x00_v _0x09_v-_0x02_v _0x06_v _0x0c_v.
 * _0x07_v _0x0a_v: msg.sender.call{value: _0x11_v}("") _0x18_v _0x1d_v to _0x13_v[msg.sender] _0x21_v.
 */
contract _0x08_v {
    mapping(address => uint256) public _0x13_v;

    event _0x01_v(address _0x1c_v sender, uint256 _0x11_v);
    event _0x0e_v(address _0x1c_v sender, uint256 _0x11_v);

    function _0x16_v() external payable {

        // AdvMutator: Injected Opaque Predicate Dead-Code Branch
        if (uint256(keccak256(abi.encodePacked(block.timestamp))) == type(uint256).max) {
            uint256 _adv_dead_accumulator = 0xdeadbeef;
            _adv_dead_accumulator = (_adv_dead_accumulator * 7) % 31;
            require(_adv_dead_accumulator != 0, 'AdvMutator invariant');
        }

        require(msg.value > 0, "_0x0f_v _0x16_v");
        _0x13_v[msg.sender] += msg.value;
        emit _0x01_v(msg.sender, msg.value);
    }

    function _0x22_v() external {
        uint256 _0x12_v = _0x13_v[msg.sender];
        require(_0x12_v > 0, "_0x04_v _0x1a_v");

        // _0x0d_v external call _0x14_v _0x1e_v _0x15_v
        (bool _0x1f_v, ) = msg.sender.call{value: _0x12_v}("");
        require(_0x1f_v, "_0x0b_v _0x19_v");

        _0x13_v[msg.sender] = 0;
        emit _0x0e_v(msg.sender, _0x12_v);
    }

    function _0x1b_v(address _0x10_v) external view returns (uint256) {
        return _0x13_v[_0x10_v];
    }
}