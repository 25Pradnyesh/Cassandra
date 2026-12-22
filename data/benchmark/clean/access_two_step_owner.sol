// Clean control written for Sentinel. Counterpart of access control: real constructor, guarded functions, two-step ownership.
pragma solidity ^0.4.24;

contract Treasury {
    address public owner;
    address public nextOwner;

    modifier onlyOwner() {
        require(msg.sender == owner);
        _;
    }

    constructor() public {
        owner = msg.sender;
    }

    function() public payable {}

    function offerOwnership(address candidate) public onlyOwner {
        nextOwner = candidate;
    }

    function acceptOwnership() public {
        require(msg.sender == nextOwner);
        owner = nextOwner;
        nextOwner = address(0);
    }

    function collect(uint amount) public onlyOwner {
        msg.sender.transfer(amount);
    }
}
