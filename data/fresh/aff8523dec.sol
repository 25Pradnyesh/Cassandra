// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract Bounty {
    bytes32 public immutable target;

    constructor(bytes32 target_) payable {
        target = target_;
    }

    function solve(string calldata answer) external {
        require(keccak256(bytes(answer)) == target, "wrong");
        payable(msg.sender).transfer(address(this).balance);
    }
}
