// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract BoxOffice {
    address public immutable organiser;
    uint256 public immutable capacity;
    uint256 public price;
    uint256 public sold;
    bool public doorsClosed;
    mapping(address => uint256) public tickets;

    event Bought(address indexed buyer, uint256 quantity);
    event Returned(address indexed buyer, uint256 quantity, uint256 amount);

    constructor(uint256 capacity_, uint256 price_) {
        organiser = msg.sender;
        capacity = capacity_;
        price = price_;
    }

    modifier onlyOrganiser() {
        require(msg.sender == organiser, "auth");
        _;
    }

    function setPrice(uint256 newPrice) external onlyOrganiser {
        require(newPrice > 0, "price");
        price = newPrice;
    }

    function buy(uint256 quantity) external payable {
        require(!doorsClosed, "closed");
        require(quantity > 0 && sold + quantity <= capacity, "quantity");
        require(msg.value == price * quantity, "payment");
        sold += quantity;
        tickets[msg.sender] += quantity;
        emit Bought(msg.sender, quantity);
    }

    function refund() external {
        require(!doorsClosed, "closed");
        uint256 quantity = tickets[msg.sender];
        require(quantity > 0, "none");
        tickets[msg.sender] = 0;
        sold -= quantity;
        uint256 amount = quantity * price;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send");
        emit Returned(msg.sender, quantity, amount);
    }

    function closeDoors() external onlyOrganiser {
        doorsClosed = true;
    }

    function withdraw() external onlyOrganiser {
        require(doorsClosed, "open");
        (bool ok, ) = organiser.call{value: address(this).balance}("");
        require(ok, "send");
    }
}
