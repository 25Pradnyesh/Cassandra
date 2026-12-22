// Clean control written for Sentinel. Counterpart of bad randomness: the outcome is a hidden committed choice against an open one, and not revealing forfeits the pot.
pragma solidity ^0.4.24;

contract MatchingPennies {
    uint public constant STAKE = 1 ether;
    address public maker;
    address public taker;
    bytes32 public commitment;
    bool public guess;
    bool public finished;
    uint public deadline;

    constructor(bytes32 hidden) public payable {
        require(msg.value == STAKE);
        maker = msg.sender;
        commitment = hidden;
    }

    function cancel() public {
        require(msg.sender == maker && taker == address(0) && !finished);
        finished = true;
        maker.transfer(STAKE);
    }

    function join(bool side) public payable {
        require(msg.value == STAKE && taker == address(0) && !finished);
        taker = msg.sender;
        guess = side;
        deadline = now + 7 days;
    }

    function reveal(bool side, bytes32 salt) public {
        require(msg.sender == maker && taker != address(0) && !finished);
        require(keccak256(abi.encodePacked(side, salt)) == commitment);
        finished = true;
        if (side == guess) {
            taker.transfer(2 * STAKE);
        } else {
            maker.transfer(2 * STAKE);
        }
    }

    function claimTimeout() public {
        require(msg.sender == taker && !finished && now > deadline);
        finished = true;
        taker.transfer(2 * STAKE);
    }
}
