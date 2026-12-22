// Clean control written for Sentinel. Counterpart of unchecked calls: a failed send restores the credit.
pragma solidity ^0.4.24;

contract Payouts {
    mapping(address => uint) public owed;

    function credit(address payee) public payable {
        require(msg.data.length == 36);
        require(owed[payee] + msg.value >= msg.value);
        owed[payee] += msg.value;
    }

    function claim() public returns (bool) {
        uint due = owed[msg.sender];
        owed[msg.sender] = 0;
        if (!msg.sender.send(due)) {
            owed[msg.sender] = due;
            return false;
        }
        return true;
    }
}
