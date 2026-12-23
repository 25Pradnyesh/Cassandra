// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract TeamGrants {
    address public immutable sponsor;

    struct Schedule {
        uint128 amount;
        uint128 released;
        uint64 first;
        uint64 span;
    }

    mapping(address => Schedule) public grants;

    event Release(address indexed member, uint256 value);

    constructor() {
        sponsor = msg.sender;
    }

    function claim() external {
        uint256 unlocked = vested(msg.sender);
        Schedule storage s = grants[msg.sender];
        uint256 due = unlocked - s.released;
        require(due != 0, "nothing");
        s.released = uint128(unlocked);
        emit Release(msg.sender, due);
        (bool sent, ) = msg.sender.call{value: due}("");
        require(sent, "send");
    }

    function create(address member, uint64 span) external payable {
        require(msg.sender == sponsor, "auth");
        require(member != address(0), "member");
        require(span != 0, "span");
        require(msg.value != 0 && msg.value <= type(uint128).max, "value");
        require(grants[member].amount == 0, "exists");
        grants[member] = Schedule(uint128(msg.value), 0, uint64(block.number), span);
    }

    function vested(address member) public view returns (uint256) {
        Schedule memory s = grants[member];
        if (s.amount == 0) return 0;
        uint256 passed = block.number - s.first;
        return passed < s.span ? (uint256(s.amount) * passed) / s.span : s.amount;
    }
}
