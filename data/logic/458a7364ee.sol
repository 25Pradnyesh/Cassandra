// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract VoucherMint {
    uint256 public constant RATE = 1000;

    struct Position {
        uint256 locked;
        uint256 outstanding;
        uint256 issued;
    }

    mapping(address => Position) public positions;
    mapping(address => uint256) public balanceOf;
    uint256 public totalSupply;

    event Transfer(address indexed from, address indexed to, uint256 amount);

    function mint() external payable {
        require(msg.value > 0, "value");
        uint256 amount = msg.value * RATE;
        Position storage p = positions[msg.sender];
        p.locked += msg.value;
        p.outstanding += amount;
        p.issued += amount;
        balanceOf[msg.sender] += amount;
        totalSupply += amount;
        emit Transfer(address(0), msg.sender, amount);
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        require(to != address(0), "zero");
        require(balanceOf[msg.sender] >= amount, "balance");
        balanceOf[msg.sender] -= amount;
        balanceOf[to] += amount;
        emit Transfer(msg.sender, to, amount);
        return true;
    }

    function redeem(uint256 amount) external {
        Position storage p = positions[msg.sender];
        require(amount > 0 && amount <= p.outstanding, "amount");
        require(balanceOf[msg.sender] >= amount, "balance");
        uint256 release = (p.locked * amount) / p.issued;
        p.outstanding -= amount;
        p.locked -= release;
        balanceOf[msg.sender] -= amount;
        totalSupply -= amount;
        emit Transfer(msg.sender, address(0), amount);
        (bool ok, ) = msg.sender.call{value: release}("");
        require(ok, "send");
    }
}
