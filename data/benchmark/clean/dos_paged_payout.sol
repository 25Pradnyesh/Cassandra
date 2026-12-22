// Clean control written for Sentinel. Counterpart of denial of service: the loop over members is paged and pays by credit, not by push.
pragma solidity ^0.4.24;

contract Dividends {
    address private owner;
    address[] private members;
    mapping(address => bool) private known;
    mapping(address => uint) public credit;
    uint private share;
    uint private cursor;
    uint private end;

    constructor() public {
        owner = msg.sender;
    }

    function addMember(address member) public {
        require(msg.sender == owner && !known[member]);
        known[member] = true;
        members.push(member);
    }

    function startRound(uint amount) public payable {
        require(msg.sender == owner && cursor == end && members.length > 0);
        require(amount * members.length / members.length == amount);
        require(msg.value == amount * members.length);
        share = amount;
        cursor = 0;
        end = members.length;
    }

    function distribute(uint count) public {
        for (uint i = 0; i < count && cursor < end; i++) {
            address member = members[cursor];
            require(credit[member] + share >= share);
            credit[member] += share;
            cursor++;
        }
    }

    function withdraw() public {
        uint amount = credit[msg.sender];
        credit[msg.sender] = 0;
        msg.sender.transfer(amount);
    }
}
