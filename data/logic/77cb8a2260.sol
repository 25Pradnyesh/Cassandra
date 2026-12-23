// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract LicenseMarket {
    uint256 public constant FEE_PERCENT = 4;
    address public immutable operator;

    mapping(address => uint256) public proceeds;
    uint256 public count;

    struct Offer {
        address vendor;
        uint256 ask;
    }

    mapping(uint256 => Offer) public offers;
    mapping(uint256 => address) public holderOf;

    event Listed(uint256 indexed id, uint256 ask);
    event Sold(uint256 indexed id, address indexed buyer);

    constructor() {
        operator = msg.sender;
    }

    function list(uint256 ask) external returns (uint256 id) {
        require(ask != 0, "price");
        id = ++count;
        offers[id] = Offer({vendor: msg.sender, ask: ask});
        emit Listed(id, ask);
    }

    function buy(uint256 id) external payable {
        Offer memory offer = offers[id];
        require(offer.vendor != address(0), "closed");
        require(msg.value == offer.ask, "price");
        delete offers[id];
        holderOf[id] = msg.sender;
        uint256 cut = (offer.ask * FEE_PERCENT) / 100;
        proceeds[operator] += cut;
        proceeds[offer.vendor] += offer.ask - cut;
        emit Sold(id, msg.sender);
    }

    function cancel(uint256 id) external {
        require(offers[id].vendor == msg.sender, "auth");
        delete offers[id];
    }

    function withdrawProceeds() external {
        uint256 value = proceeds[msg.sender];
        require(value != 0, "nothing");
        proceeds[msg.sender] = 0;
        (bool sent, ) = payable(msg.sender).call{value: value}("");
        require(sent, "send");
    }
}
