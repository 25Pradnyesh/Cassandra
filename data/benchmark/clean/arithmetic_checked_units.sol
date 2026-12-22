// Clean control written for Sentinel. Counterpart of arithmetic: every add, subtract and multiply is range checked.
pragma solidity ^0.4.24;

contract Credits {
    uint public constant PRICE = 1 finney;
    mapping(address => uint) public units;

    function buy() public payable {
        require(msg.value > 0 && msg.value % PRICE == 0);
        uint bought = msg.value / PRICE;
        require(units[msg.sender] + bought >= bought);
        units[msg.sender] += bought;
    }

    function redeem(uint count) public {
        require(count > 0 && units[msg.sender] >= count);
        uint refund = count * PRICE;
        require(refund / PRICE == count);
        units[msg.sender] -= count;
        msg.sender.transfer(refund);
    }
}
