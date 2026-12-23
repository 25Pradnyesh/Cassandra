// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract RoyaltyShares {
    uint256 private constant SCALE = 1e18;
    uint256 public constant SUPPLY = 1000;

    mapping(address => uint256) public sharesOf;
    mapping(address => uint256) public checkpoint;
    mapping(address => uint256) public owed;
    uint256 public perShare;

    event Received(uint256 amount);
    event Moved(address indexed from, address indexed to, uint256 amount);

    constructor() {
        sharesOf[msg.sender] = SUPPLY;
    }

    receive() external payable {
        perShare += (msg.value * SCALE) / SUPPLY;
        emit Received(msg.value);
    }

    function pending(address holder) public view returns (uint256) {
        return owed[holder] + (sharesOf[holder] * (perShare - checkpoint[holder])) / SCALE;
    }

    function transfer(address to, uint256 amount) external {
        require(to != address(0), "zero");
        require(sharesOf[msg.sender] >= amount, "shares");
        sharesOf[msg.sender] -= amount;
        sharesOf[to] += amount;
        emit Moved(msg.sender, to, amount);
    }

    function claim() external {
        uint256 due = pending(msg.sender);
        require(due > 0, "nothing");
        require(due <= address(this).balance, "balance");
        owed[msg.sender] = 0;
        checkpoint[msg.sender] = perShare;
        (bool ok, ) = msg.sender.call{value: due}("");
        require(ok, "send");
    }
}
