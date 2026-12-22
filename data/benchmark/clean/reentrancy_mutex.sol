// Clean control written for Sentinel. Counterpart of reentrancy: state is written after the call, but every entry point shares one lock and no getter exposes the stale value.
pragma solidity ^0.4.24;

contract Locker {
    mapping(address => uint) private balances;
    bool private entered;

    modifier lock() {
        require(!entered);
        entered = true;
        _;
        entered = false;
    }

    function deposit() public payable lock {
        require(balances[msg.sender] + msg.value >= msg.value);
        balances[msg.sender] += msg.value;
    }

    function withdrawAll() public lock {
        uint amount = balances[msg.sender];
        require(amount > 0);
        require(msg.sender.call.value(amount)());
        balances[msg.sender] = 0;
    }
}
