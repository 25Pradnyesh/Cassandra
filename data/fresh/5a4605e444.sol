// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract CreditLedger {
    mapping(address => uint256) public credit;

    function add() external payable {
        credit[msg.sender] += msg.value;
    }

    function move(address to, uint256 amount) external {
        credit[msg.sender] -= amount;
        credit[to] += amount;
    }

    function cashOut() external {
        uint256 amount = credit[msg.sender];
        (bool ok,) = msg.sender.call{value: amount}("");
        require(ok, "send");
        credit[msg.sender] = 0;
    }
}
