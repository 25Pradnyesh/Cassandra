// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ClubPass {
    address public immutable club;

    uint256 public constant PRICE = 0.05 ether;
    uint256 public constant PERIOD = 200_000;
    uint256 public constant MAX_PERIODS = 24;

    mapping(address => uint256) public paidUntil;

    event Extended(address indexed account, uint256 expiry);

    constructor() {
        club = msg.sender;
    }

    function isMember(address account) public view returns (bool) {
        return remaining(account) != 0;
    }

    function remaining(address account) public view returns (uint256) {
        uint256 expiry = paidUntil[account];
        return expiry > block.number ? expiry - block.number : 0;
    }

    function renew(uint256 periods) external payable {
        require(periods != 0, "periods");
        require(periods <= MAX_PERIODS, "periods");
        require(msg.value == PRICE * periods, "payment");
        uint256 expiry = block.number + remaining(msg.sender) + PERIOD * periods;
        paidUntil[msg.sender] = expiry;
        emit Extended(msg.sender, expiry);
    }

    function collect() external {
        require(msg.sender == club, "auth");
        uint256 takings = address(this).balance;
        require(takings != 0, "nothing");
        (bool sent, ) = msg.sender.call{value: takings}("");
        require(sent, "send");
    }
}
