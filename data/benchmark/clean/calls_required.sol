// Clean control written for Sentinel. Counterpart of unchecked calls: the low-level call result is required, and only the owner can call.
pragma solidity ^0.4.24;

contract Payer {
    address private owner;

    constructor() public payable {
        owner = msg.sender;
    }

    function() public payable {}

    function pay(address to, uint value) public {
        require(msg.sender == owner);
        require(msg.data.length == 68);
        require(to != address(0));
        require(to.call.value(value)());
    }
}
