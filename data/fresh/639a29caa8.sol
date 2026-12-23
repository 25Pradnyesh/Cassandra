// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IPool {
    function reserves() external view returns (uint256 tokenSide, uint256 etherSide);
    function averagePrice(uint256 window) external view returns (uint256);
}

interface IToken {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
}

contract PawnShop {
    IPool public immutable pool;
    IToken public immutable token;
    mapping(address => uint256) public pledged;
    mapping(address => uint256) public debt;

    constructor(IPool pool_, IToken token_) payable {
        pool = pool_;
        token = token_;
    }

    function price() public view returns (uint256) {
        (uint256 tokenSide, uint256 etherSide) = pool.reserves();
        return etherSide * 1e18 / tokenSide;
    }

    function pledge(uint256 amount) external {
        pledged[msg.sender] += amount;
        require(token.transferFrom(msg.sender, address(this), amount), "token");
    }

    function borrow(uint256 amount) external {
        uint256 limit = pledged[msg.sender] * price() / 1e18 / 2;
        require(debt[msg.sender] + amount <= limit, "limit");
        debt[msg.sender] += amount;
        payable(msg.sender).transfer(amount);
    }

    function repay() external payable {
        debt[msg.sender] -= msg.value;
    }

    function release(uint256 amount) external {
        require(debt[msg.sender] == 0, "debt");
        pledged[msg.sender] -= amount;
        require(token.transfer(msg.sender, amount), "token");
    }
}
