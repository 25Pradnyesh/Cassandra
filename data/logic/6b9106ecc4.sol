// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract SeasonPool {
    enum Phase { Running, Settled }

    Phase public phase;
    address public immutable organiser;
    uint256 public prize;
    uint256 public totalPoints;
    mapping(address => uint256) public points;

    event Payout(address indexed player, uint256 value);

    constructor() {
        organiser = msg.sender;
    }

    function award(address player, uint256 score) external {
        _requireRunningOrganiser();
        totalPoints += score;
        points[player] += score;
    }

    function fund() external payable {
        require(phase == Phase.Running, "closed");
        prize += msg.value;
    }

    function close() external {
        _requireRunningOrganiser();
        require(totalPoints != 0, "empty");
        phase = Phase.Settled;
    }

    function claim() external {
        require(phase == Phase.Settled, "open");
        uint256 score = points[msg.sender];
        require(score != 0, "none");
        points[msg.sender] = 0;
        uint256 value = (prize * score) / totalPoints;
        emit Payout(msg.sender, value);
        (bool sent, ) = msg.sender.call{value: value}("");
        require(sent, "send");
    }

    function _requireRunningOrganiser() private view {
        require(msg.sender == organiser, "auth");
        require(phase == Phase.Running, "closed");
    }
}
