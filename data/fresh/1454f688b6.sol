// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract Bounty {
    bytes32 public immutable target;
    mapping(address => bytes32) public sealedBy;
    mapping(address => uint256) public sealedAt;

    constructor(bytes32 target_) payable {
        target = target_;
    }

    function commit(bytes32 seal) external {
        sealedBy[msg.sender] = seal;
        sealedAt[msg.sender] = block.number;
    }

    function solve(string calldata answer, bytes32 salt) external {
        require(sealedAt[msg.sender] != 0 && block.number > sealedAt[msg.sender], "commit first");
        require(sealedBy[msg.sender] == keccak256(abi.encode(msg.sender, answer, salt)), "seal");
        require(keccak256(bytes(answer)) == target, "wrong");
        payable(msg.sender).transfer(address(this).balance);
    }
}
