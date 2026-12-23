// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract Coupons {
    address public immutable issuer = msg.sender;
    mapping(address => uint256) public held;

    function issue(address to, uint256 amount) external {
        require(msg.sender == issuer, "issuer");
        held[to] += amount;
    }

    function give(address to, uint256 amount) external {
        uint256 mine = held[msg.sender];
        require(mine >= amount, "held");
        unchecked {
            held[msg.sender] = mine - amount;
        }
        held[to] += amount;
    }
}
