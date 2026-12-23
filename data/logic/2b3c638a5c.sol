// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract PrintShop {
    address public immutable merchant;
    uint256 public immutable unitPrice;
    uint256 public stock;
    uint256 public revenue;
    mapping(address => uint256) public ordered;

    event Ordered(address indexed buyer, uint256 quantity);
    event Restocked(uint256 quantity);

    constructor(uint256 unitPrice_, uint256 stock_) {
        require(unitPrice_ > 0, "price");
        merchant = msg.sender;
        unitPrice = unitPrice_;
        stock = stock_;
    }

    modifier onlyMerchant() {
        require(msg.sender == merchant, "auth");
        _;
    }

    function order(uint256 quantity) external payable {
        require(quantity > 0 && quantity <= stock, "stock");
        uint256 cost = quantity * unitPrice;
        require(msg.value >= cost, "payment");
        stock -= quantity;
        ordered[msg.sender] += quantity;
        revenue += cost;
        emit Ordered(msg.sender, quantity);
    }

    function restock(uint256 quantity) external onlyMerchant {
        stock += quantity;
        emit Restocked(quantity);
    }

    function withdrawRevenue() external onlyMerchant {
        uint256 amount = revenue;
        require(amount > 0, "nothing");
        revenue = 0;
        (bool ok, ) = merchant.call{value: amount}("");
        require(ok, "send");
    }
}
