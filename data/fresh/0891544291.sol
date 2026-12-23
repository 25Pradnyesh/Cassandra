// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract CoinToss {
    struct Round {
        address host;
        address guest;
        bytes32 sealed_;
        bool guess;
        uint256 deadline;
    }

    uint256 public constant STAKE = 0.1 ether;
    Round[] public rounds;

    function open(bytes32 sealed_) external payable {
        require(msg.value == STAKE, "stake");
        rounds.push(Round(msg.sender, address(0), sealed_, false, 0));
    }

    function join(uint256 id, bool guess) external payable {
        Round storage r = rounds[id];
        require(msg.value == STAKE && r.guest == address(0) && r.host != address(0), "join");
        r.guest = msg.sender;
        r.guess = guess;
        r.deadline = block.timestamp + 1 days;
    }

    function reveal(uint256 id, bool side, bytes32 salt) external {
        Round memory r = rounds[id];
        require(r.guest != address(0), "guest");
        require(keccak256(abi.encode(r.host, side, salt)) == r.sealed_, "seal");
        delete rounds[id];
        payable(side == r.guess ? r.guest : r.host).transfer(2 * STAKE);
    }

    function expire(uint256 id) external {
        Round memory r = rounds[id];
        require(r.guest != address(0) && block.timestamp > r.deadline, "early");
        delete rounds[id];
        payable(r.guest).transfer(2 * STAKE);
    }
}
