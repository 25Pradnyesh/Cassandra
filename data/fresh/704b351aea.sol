// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract HighestOffer {
    address public leader;
    uint256 public best;
    uint256 public immutable closes = block.timestamp + 7 days;
    address public immutable seller = msg.sender;
    mapping(address => uint256) public refunds;

    function offer() external payable {
        require(block.timestamp < closes, "closed");
        require(msg.value > best, "low");
        payable(leader).transfer(best);
        leader = msg.sender;
        best = msg.value;
    }

    function takeRefund() external {
        uint256 amount = refunds[msg.sender];
        refunds[msg.sender] = 0;
        payable(msg.sender).transfer(amount);
    }

    function finish() external {
        require(block.timestamp >= closes, "open");
        uint256 amount = best;
        best = 0;
        payable(seller).transfer(amount);
    }
}
