// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ArcadeCredits {
    uint256 public constant CREDIT_PRICE = 0.001 ether;
    uint256 public constant BULK = 100;
    uint256 public constant BONUS = 20;

    address public immutable owner;
    uint256 public earnings;
    mapping(address => uint256) public credits;

    event Bought(address indexed player, uint256 amount);
    event Played(address indexed player, uint256 indexed machine, uint256 cost);

    constructor() {
        owner = msg.sender;
    }

    function buy(uint256 amount) external payable {
        require(amount > 0, "amount");
        require(msg.value == amount * CREDIT_PRICE, "payment");
        uint256 total = amount;
        if (amount >= BULK) {
            total += (amount / BULK) * BONUS;
        }
        credits[msg.sender] += total;
        emit Bought(msg.sender, total);
    }

    function play(uint256 machine, uint256 cost) external {
        require(cost > 0 && credits[msg.sender] >= cost, "credits");
        credits[msg.sender] -= cost;
        earnings += cost * CREDIT_PRICE;
        emit Played(msg.sender, machine, cost);
    }

    function cashOut(uint256 amount) external {
        require(amount > 0 && credits[msg.sender] >= amount, "credits");
        credits[msg.sender] -= amount;
        (bool ok, ) = msg.sender.call{value: amount * CREDIT_PRICE}("");
        require(ok, "send");
    }

    function collect() external {
        require(msg.sender == owner, "auth");
        uint256 value = earnings;
        earnings = 0;
        (bool ok, ) = owner.call{value: value}("");
        require(ok, "send");
    }
}
