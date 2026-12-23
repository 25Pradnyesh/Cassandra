// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract PrintShop {
    uint256 public stock;
    uint256 public immutable unitPrice;
    address public immutable merchant;

    mapping(address => uint256) public ordered;
    mapping(address => uint256) public balances;

    event Sale(address indexed buyer, uint256 count, uint256 cost);

    constructor(uint256 price, uint256 initialStock) {
        require(price != 0, "price");
        merchant = msg.sender;
        unitPrice = price;
        stock = initialStock;
    }

    function order(uint256 count) external payable {
        require(count != 0, "stock");
        require(count <= stock, "stock");
        uint256 cost = unitPrice * count;
        require(msg.value >= cost, "payment");
        stock -= count;
        ordered[msg.sender] += count;
        balances[merchant] += cost;
        balances[msg.sender] += msg.value - cost;
        emit Sale(msg.sender, count, cost);
    }

    function withdraw() external {
        uint256 value = balances[msg.sender];
        require(value != 0, "nothing");
        balances[msg.sender] = 0;
        (bool sent, ) = msg.sender.call{value: value}("");
        require(sent, "send");
    }

    function restock(uint256 count) external {
        require(msg.sender == merchant, "auth");
        stock += count;
    }
}
