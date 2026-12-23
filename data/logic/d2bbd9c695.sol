// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract ClubPass {
    uint256 public constant PERIOD = 200_000;
    uint256 public constant PRICE = 0.05 ether;
    uint256 public constant MAX_PERIODS = 24;

    address public immutable club;
    mapping(address => uint256) public paidUntil;

    event Renewed(address indexed member, uint256 until);

    constructor() {
        club = msg.sender;
    }

    function renew(uint256 periods) external payable {
        require(periods > 0 && periods <= MAX_PERIODS, "periods");
        require(msg.value == periods * PRICE, "payment");
        uint256 until = block.number + periods * PERIOD;
        paidUntil[msg.sender] = until;
        emit Renewed(msg.sender, until);
    }

    function isMember(address who) external view returns (bool) {
        return paidUntil[who] > block.number;
    }

    function remaining(address who) external view returns (uint256) {
        if (paidUntil[who] <= block.number) {
            return 0;
        }
        return paidUntil[who] - block.number;
    }

    function collect() external {
        require(msg.sender == club, "auth");
        (bool ok, ) = club.call{value: address(this).balance}("");
        require(ok, "send");
    }
}
