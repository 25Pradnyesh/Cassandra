// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract LicenseMarket {
    struct Listing {
        address seller;
        uint256 price;
        bool open;
    }

    address public immutable operator;
    uint256 public constant FEE_PERCENT = 4;
    uint256 public count;
    uint256 public operatorFees;
    mapping(uint256 => Listing) public listings;
    mapping(uint256 => address) public holderOf;
    mapping(address => uint256) public proceeds;

    event Listed(uint256 indexed id, uint256 price);
    event Sold(uint256 indexed id, address indexed buyer);

    constructor() {
        operator = msg.sender;
    }

    function list(uint256 price) external returns (uint256 id) {
        require(price > 0, "price");
        id = ++count;
        listings[id] = Listing(msg.sender, price, true);
        emit Listed(id, price);
    }

    function cancel(uint256 id) external {
        require(listings[id].seller == msg.sender, "auth");
        require(listings[id].open, "closed");
        listings[id].open = false;
    }

    function buy(uint256 id) external payable {
        Listing storage item = listings[id];
        require(item.open, "closed");
        require(msg.value == item.price, "price");
        item.open = false;
        holderOf[id] = msg.sender;
        uint256 fee = (msg.value * FEE_PERCENT) / 100;
        operatorFees += fee;
        proceeds[item.seller] += msg.value;
        emit Sold(id, msg.sender);
    }

    function withdrawProceeds() external {
        uint256 amount = proceeds[msg.sender];
        require(amount > 0, "nothing");
        proceeds[msg.sender] = 0;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send");
    }

    function withdrawFees() external {
        require(msg.sender == operator, "auth");
        uint256 amount = operatorFees;
        operatorFees = 0;
        (bool ok, ) = operator.call{value: amount}("");
        require(ok, "send");
    }
}
