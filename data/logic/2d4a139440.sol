// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract TeamGrants {
    struct Grant {
        uint256 total;
        uint256 claimed;
        uint256 start;
        uint256 length;
    }

    address public immutable sponsor;
    mapping(address => Grant) public grants;

    event Created(address indexed member, uint256 total, uint256 length);
    event Claimed(address indexed member, uint256 amount);

    constructor() {
        sponsor = msg.sender;
    }

    function create(address member, uint256 length) external payable {
        require(msg.sender == sponsor, "auth");
        require(member != address(0) && length > 0 && msg.value > 0, "input");
        require(grants[member].total == 0, "exists");
        grants[member] = Grant(msg.value, 0, block.number, length);
        emit Created(member, msg.value, length);
    }

    function vested(address member) public view returns (uint256) {
        Grant storage g = grants[member];
        if (g.total == 0) {
            return 0;
        }
        uint256 elapsed = block.number - g.start;
        if (elapsed >= g.length) {
            return g.total;
        }
        return (g.total * elapsed) / g.length;
    }

    function claim() external {
        Grant storage g = grants[msg.sender];
        uint256 amount = vested(msg.sender) - g.claimed;
        require(amount > 0, "nothing");
        g.claimed = amount;
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send");
        emit Claimed(msg.sender, amount);
    }
}
