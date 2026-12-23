// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract JobEscrow {
    enum State { None, Open, Done, Returned }

    struct Job {
        address client;
        address worker;
        uint256 amount;
        State state;
    }

    address public immutable platform;
    uint256 public constant FEE_BPS = 500;
    uint256 public jobCount;
    uint256 public locked;
    uint256 public totalOwed;
    mapping(uint256 => Job) public jobs;
    mapping(address => uint256) public owed;

    constructor() {
        platform = msg.sender;
    }

    function open(address worker) external payable returns (uint256 id) {
        require(worker != address(0) && msg.value > 0, "input");
        id = ++jobCount;
        jobs[id] = Job(msg.sender, worker, msg.value, State.Open);
        locked += msg.value;
    }

    function release(uint256 id) external {
        Job storage job = jobs[id];
        require(job.state == State.Open, "state");
        require(msg.sender == job.client || msg.sender == platform, "auth");
        job.state = State.Done;
        locked -= job.amount;
        _credit(job.worker, job.amount - (job.amount * FEE_BPS) / 10_000);
    }

    function refund(uint256 id) external {
        Job storage job = jobs[id];
        require(job.state == State.Open, "state");
        require(msg.sender == job.worker || msg.sender == platform, "auth");
        job.state = State.Returned;
        _credit(job.client, job.amount);
    }

    function withdraw() external {
        uint256 amount = owed[msg.sender];
        require(amount > 0, "nothing");
        owed[msg.sender] = 0;
        totalOwed -= amount;
        _send(msg.sender, amount);
    }

    function collectFees() external {
        require(msg.sender == platform, "auth");
        uint256 free = address(this).balance - locked - totalOwed;
        _send(platform, free);
    }

    function _credit(address who, uint256 amount) private {
        owed[who] += amount;
        totalOwed += amount;
    }

    function _send(address to, uint256 amount) private {
        (bool ok, ) = to.call{value: amount}("");
        require(ok, "send");
    }
}
