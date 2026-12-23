// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ArcadeCredits {
    uint256 public constant BULK = 100;
    uint256 public constant BONUS = 20;
    uint256 public constant CREDIT_PRICE = 0.001 ether;

    struct Wallet {
        uint256 bought;
        uint256 gifted;
    }

    mapping(address => Wallet) public wallets;
    uint256 public takings;
    address public immutable owner;

    event Spent(address indexed player, uint256 indexed machine, uint256 cost);

    constructor() {
        owner = msg.sender;
    }

    function cashOut(uint256 count) external {
        require(count != 0, "credits");
        Wallet storage w = wallets[msg.sender];
        require(w.bought >= count, "credits");
        w.bought -= count;
        _send(msg.sender, count * CREDIT_PRICE);
    }

    function buy(uint256 count) external payable {
        require(count != 0, "amount");
        require(msg.value == CREDIT_PRICE * count, "payment");
        Wallet storage w = wallets[msg.sender];
        w.bought += count;
        w.gifted += (count / BULK) * BONUS;
    }

    function play(uint256 machine, uint256 cost) external {
        require(cost != 0, "cost");
        Wallet storage w = wallets[msg.sender];
        uint256 free = cost < w.gifted ? cost : w.gifted;
        uint256 rest = cost - free;
        require(w.bought >= rest, "credits");
        w.gifted -= free;
        w.bought -= rest;
        takings += rest * CREDIT_PRICE;
        emit Spent(msg.sender, machine, cost);
    }

    function credits(address player) external view returns (uint256) {
        return wallets[player].bought + wallets[player].gifted;
    }

    function collect() external {
        require(msg.sender == owner, "auth");
        uint256 value = takings;
        takings = 0;
        _send(owner, value);
    }

    function _send(address to, uint256 value) private {
        (bool sent, ) = to.call{value: value}("");
        require(sent, "send");
    }
}
