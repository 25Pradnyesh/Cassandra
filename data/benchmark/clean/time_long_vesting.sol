// Clean control written for Sentinel. Counterpart of time manipulation: a lock of at least 30 days, where seconds of miner drift gain nothing.
pragma solidity ^0.4.24;

contract Vesting {
    address public beneficiary;
    uint public releaseTime;

    constructor(address recipient, uint duration) public payable {
        require(recipient != address(0));
        require(duration >= 30 days && duration <= 3650 days);
        beneficiary = recipient;
        releaseTime = now + duration;
    }

    function release() public {
        require(msg.sender == beneficiary && now >= releaseTime);
        beneficiary.transfer(address(this).balance);
    }
}
