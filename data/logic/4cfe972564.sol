// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract JobEscrow {
    uint256 public constant FEE_BPS = 500;
    address public immutable platform;

    struct Job {
        address client;
        address worker;
        uint256 value;
    }

    mapping(uint256 => Job) public jobs;
    mapping(address => uint256) public owed;
    uint256 public fees;
    uint256 public jobCount;

    event Settled(uint256 indexed id, address indexed to, uint256 value);

    constructor() {
        platform = msg.sender;
    }

    function open(address worker) external payable returns (uint256 id) {
        require(msg.value != 0, "value");
        require(worker != address(0), "worker");
        id = ++jobCount;
        jobs[id] = Job({client: msg.sender, worker: worker, value: msg.value});
    }

    function refund(uint256 id) external {
        Job memory job = _take(id);
        require(msg.sender == job.worker || msg.sender == platform, "auth");
        owed[job.client] += job.value;
        emit Settled(id, job.client, job.value);
    }

    function release(uint256 id) external {
        Job memory job = _take(id);
        require(msg.sender == job.client || msg.sender == platform, "auth");
        uint256 cut = (job.value * FEE_BPS) / 10_000;
        fees += cut;
        owed[job.worker] += job.value - cut;
        emit Settled(id, job.worker, job.value - cut);
    }

    function withdraw() external {
        uint256 value = owed[msg.sender];
        require(value != 0, "nothing");
        owed[msg.sender] = 0;
        _pay(msg.sender, value);
    }

    function collectFees() external {
        require(msg.sender == platform, "auth");
        uint256 value = fees;
        fees = 0;
        _pay(platform, value);
    }

    function _take(uint256 id) private returns (Job memory job) {
        job = jobs[id];
        require(job.value != 0, "closed");
        delete jobs[id];
    }

    function _pay(address to, uint256 value) private {
        (bool sent, ) = to.call{value: value}("");
        require(sent, "send");
    }
}
