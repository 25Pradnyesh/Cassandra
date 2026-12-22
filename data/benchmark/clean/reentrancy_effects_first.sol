// Clean control written for Sentinel. Counterpart of reentrancy: the balance drops before a 2300-gas transfer.
pragma solidity ^0.4.24;

contract Savings {
    mapping(address => uint) private balances;

    function deposit() public payable {
        require(balances[msg.sender] + msg.value >= msg.value);
        balances[msg.sender] += msg.value;
    }

    function withdraw(uint amount) public {
        require(balances[msg.sender] >= amount);
        balances[msg.sender] -= amount;
        msg.sender.transfer(amount);
    }
}
