// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract VoucherMint {
    uint256 public totalSupply;
    uint256 public constant RATE = 1000;

    mapping(address => uint256) public balanceOf;
    mapping(address => uint256) public collateral;
    mapping(address => uint256) public debt;

    event Transfer(address indexed sender, address indexed recipient, uint256 value);

    function transfer(address recipient, uint256 value) external returns (bool) {
        require(recipient != address(0), "zero");
        _move(msg.sender, recipient, value);
        return true;
    }

    function mint() external payable {
        require(msg.value != 0, "value");
        uint256 value = msg.value * RATE;
        collateral[msg.sender] += msg.value;
        debt[msg.sender] += value;
        totalSupply += value;
        balanceOf[msg.sender] += value;
        emit Transfer(address(0), msg.sender, value);
    }

    function redeem(uint256 value) external {
        uint256 open = debt[msg.sender];
        require(value != 0 && value <= open, "amount");
        uint256 out = (collateral[msg.sender] * value) / open;
        debt[msg.sender] = open - value;
        collateral[msg.sender] -= out;
        _move(msg.sender, address(0), value);
        totalSupply -= value;
        (bool sent, ) = msg.sender.call{value: out}("");
        require(sent, "send");
    }

    function _move(address from, address to, uint256 value) private {
        uint256 held = balanceOf[from];
        require(held >= value, "balance");
        balanceOf[from] = held - value;
        if (to != address(0)) {
            balanceOf[to] += value;
        }
        emit Transfer(from, to, value);
    }
}
