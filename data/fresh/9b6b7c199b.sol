// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract Subscription {
    address public immutable maker = msg.sender;
    address public manager;
    uint256 public price;
    mapping(address => uint256) public paidUntil;

    function initialize(address manager_, uint256 price_) external {
        require(msg.sender == maker && manager == address(0), "done");
        require(manager_ != address(0), "manager");
        manager = manager_;
        price = price_;
    }

    function pay() external payable {
        require(price != 0 && msg.value == price, "price");
        paidUntil[msg.sender] = block.timestamp + 30 days;
    }

    function collect() external {
        require(msg.sender == manager, "manager");
        payable(manager).transfer(address(this).balance);
    }
}

contract SubscriptionFactory {
    event Created(address subscription);

    function create(uint256 price) external {
        Subscription made = new Subscription();
        made.initialize(msg.sender, price);
        emit Created(address(made));
    }
}
