// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract SeasonPool {
    address public immutable organiser;
    bool public closed;
    uint256 public totalPoints;
    mapping(address => uint256) public points;
    mapping(address => bool) public paid;

    event Funded(address indexed from, uint256 amount);
    event Awarded(address indexed player, uint256 amount);
    event Paid(address indexed player, uint256 amount);

    constructor() {
        organiser = msg.sender;
    }

    modifier onlyOrganiser() {
        require(msg.sender == organiser, "auth");
        _;
    }

    function fund() external payable {
        require(!closed, "closed");
        emit Funded(msg.sender, msg.value);
    }

    function award(address player, uint256 amount) external onlyOrganiser {
        require(!closed, "closed");
        points[player] += amount;
        totalPoints += amount;
        emit Awarded(player, amount);
    }

    function close() external onlyOrganiser {
        require(!closed, "closed");
        require(totalPoints > 0, "empty");
        closed = true;
    }

    function claim() external {
        require(closed, "open");
        require(!paid[msg.sender], "paid");
        uint256 mine = points[msg.sender];
        require(mine > 0, "none");
        paid[msg.sender] = true;
        uint256 amount = (address(this).balance * mine) / totalPoints;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send");
        emit Paid(msg.sender, amount);
    }
}
