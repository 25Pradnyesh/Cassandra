// Clean control written for Sentinel. Counterpart of arithmetic: the batch total is checked for multiplication overflow, and the loop is capped.
pragma solidity ^0.4.24;

contract BatchToken {
    uint public totalSupply = 1000000;
    mapping(address => uint) public balanceOf;

    event Transfer(address indexed from, address indexed to, uint value);

    constructor() public {
        balanceOf[msg.sender] = totalSupply;
    }

    function sendMany(uint value, address[] to) public {
        require(to.length > 0 && to.length <= 20);
        uint total = value * to.length;
        require(total / to.length == value);
        require(balanceOf[msg.sender] >= total);
        balanceOf[msg.sender] -= total;
        for (uint i = 0; i < to.length; i++) {
            require(balanceOf[to[i]] + value >= value);
            balanceOf[to[i]] += value;
            emit Transfer(msg.sender, to[i], value);
        }
    }
}
