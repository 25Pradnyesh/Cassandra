// Clean control written for Sentinel. Counterpart of price oracle and front running: no external price source, and the buyer caps the price they accept.
pragma solidity ^0.4.24;

contract Shop {
    address public owner;
    uint public price = 1 ether;
    uint public stock = 100;
    mapping(address => uint) public items;

    constructor() public {
        owner = msg.sender;
    }

    function setPrice(uint value) public {
        require(msg.sender == owner);
        price = value;
    }

    function buy(uint maxPrice) public payable {
        require(stock > 0 && price <= maxPrice && msg.value >= price);
        stock--;
        items[msg.sender]++;
        msg.sender.transfer(msg.value - price);
    }

    function collect() public {
        require(msg.sender == owner);
        owner.transfer(address(this).balance);
    }
}
