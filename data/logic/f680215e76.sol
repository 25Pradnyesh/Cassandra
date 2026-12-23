// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract RoyaltyShares {
    uint256 public constant SUPPLY = 1000;
    uint256 private constant PRECISION = 1e18;

    uint256 public accumulated;
    mapping(address => uint256) public sharesOf;

    struct Position {
        uint256 seen;
        uint256 stored;
    }

    mapping(address => Position) private positions;

    event Deposit(uint256 value);
    event Transfer(address indexed sender, address indexed recipient, uint256 count);

    constructor() {
        sharesOf[msg.sender] = SUPPLY;
    }

    receive() external payable {
        accumulated += (msg.value * PRECISION) / SUPPLY;
        emit Deposit(msg.value);
    }

    function claim() external {
        _sync(msg.sender);
        uint256 value = positions[msg.sender].stored;
        require(value != 0, "nothing");
        positions[msg.sender].stored = 0;
        (bool sent, ) = msg.sender.call{value: value}("");
        require(sent, "send");
    }

    function transfer(address recipient, uint256 count) external {
        require(recipient != address(0), "zero");
        _sync(msg.sender);
        _sync(recipient);
        require(sharesOf[msg.sender] >= count, "shares");
        sharesOf[msg.sender] -= count;
        sharesOf[recipient] += count;
        emit Transfer(msg.sender, recipient, count);
    }

    function pending(address account) public view returns (uint256) {
        Position storage p = positions[account];
        return p.stored + (sharesOf[account] * (accumulated - p.seen)) / PRECISION;
    }

    function _sync(address account) private {
        positions[account].stored = pending(account);
        positions[account].seen = accumulated;
    }
}
