// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract Payroll {
    address public immutable boss = msg.sender;
    mapping(address => uint256) public owed;

    receive() external payable {}

    function promise_(address worker, uint256 amount) external {
        require(msg.sender == boss, "boss");
        owed[worker] += amount;
    }

    function claim() external {
        uint256 amount = owed[msg.sender];
        owed[msg.sender] = 0;
        bool sent = payable(msg.sender).send(amount);
        require(sent, "send");
    }
}
