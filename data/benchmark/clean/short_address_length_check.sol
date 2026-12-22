// Clean control written for Sentinel. Counterpart of short addresses: transfer rejects calldata that is not exactly 68 bytes.
pragma solidity ^0.4.24;

contract Coin {
    mapping(address => uint) public balanceOf;

    event Transfer(address indexed from, address indexed to, uint value);

    constructor() public {
        balanceOf[msg.sender] = 10000;
    }

    function transfer(address to, uint value) public returns (bool) {
        require(msg.data.length == 68);
        require(to != address(0));
        require(balanceOf[msg.sender] >= value);
        require(balanceOf[to] + value >= value);
        balanceOf[msg.sender] -= value;
        balanceOf[to] += value;
        emit Transfer(msg.sender, to, value);
        return true;
    }
}
