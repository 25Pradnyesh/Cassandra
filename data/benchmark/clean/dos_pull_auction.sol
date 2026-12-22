// Clean control written for Sentinel. Counterpart of denial of service: outbid bidders pull refunds, so none can block the next bid.
pragma solidity ^0.4.24;

contract Auction {
    address public seller;
    address public highestBidder;
    uint public highestBid;
    bool public closed;
    mapping(address => uint) public pending;

    constructor() public {
        seller = msg.sender;
    }

    function bid() public payable {
        require(!closed && msg.value > highestBid);
        credit(highestBidder, highestBid);
        highestBidder = msg.sender;
        highestBid = msg.value;
    }

    function close() public {
        require(msg.sender == seller && !closed);
        closed = true;
        credit(seller, highestBid);
    }

    function withdraw() public {
        uint amount = pending[msg.sender];
        pending[msg.sender] = 0;
        msg.sender.transfer(amount);
    }

    function credit(address account, uint amount) private {
        require(pending[account] + amount >= amount);
        pending[account] += amount;
    }
}
