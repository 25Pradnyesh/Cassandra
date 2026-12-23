// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract BoxOffice {
    struct Holding {
        uint128 seats;
        uint128 paid;
    }

    uint256 public immutable capacity;
    address public immutable organiser;
    bool public doorsClosed;
    uint128 public price;
    uint256 public sold;
    mapping(address => Holding) public holdings;

    event Purchase(address indexed who, uint256 seats, uint256 value);
    event Refund(address indexed who, uint256 value);

    constructor(uint256 seatsAvailable, uint128 initialPrice) {
        require(initialPrice != 0, "price");
        organiser = msg.sender;
        capacity = seatsAvailable;
        price = initialPrice;
    }

    function buy(uint128 seats) external payable {
        require(!doorsClosed, "closed");
        require(seats != 0 && sold + seats <= capacity, "quantity");
        require(msg.value == uint256(price) * seats, "payment");
        require(msg.value <= type(uint128).max, "size");
        Holding storage h = holdings[msg.sender];
        h.seats += seats;
        h.paid += uint128(msg.value);
        sold += seats;
        emit Purchase(msg.sender, seats, msg.value);
    }

    function refund() external {
        require(!doorsClosed, "closed");
        Holding memory h = holdings[msg.sender];
        require(h.seats != 0, "none");
        delete holdings[msg.sender];
        sold -= h.seats;
        emit Refund(msg.sender, h.paid);
        (bool sent, ) = msg.sender.call{value: h.paid}("");
        require(sent, "send");
    }

    function setPrice(uint128 next) external {
        require(msg.sender == organiser, "auth");
        require(next != 0, "price");
        price = next;
    }

    function closeDoors() external {
        require(msg.sender == organiser, "auth");
        doorsClosed = true;
    }

    function withdraw() external {
        require(msg.sender == organiser, "auth");
        require(doorsClosed, "open");
        (bool sent, ) = msg.sender.call{value: address(this).balance}("");
        require(sent, "send");
    }
}
