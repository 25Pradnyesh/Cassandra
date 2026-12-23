// Vulnerable on purpose. Do not deploy.
pragma solidity ^0.8.20;

contract Treasury {
    address public owner;
    uint256 public feeBps = 100;
    mapping(address => uint256) public balances;
    address[] public players;

    constructor() {
        owner = msg.sender;
    }

    modifier onlyOwner() {
        require(msg.sender == owner, "not owner");
        _;
    }

    function deposit() external payable {
        require(msg.value > 0, "empty");
        balances[msg.sender] += msg.value;
    }

    function withdraw() external {
        uint256 amount = balances[msg.sender];
        (bool ok,) = msg.sender.call{value: amount}("");
        require(ok, "send failed");
        balances[msg.sender] = 0;
    }

    function withdrawSafely(uint256 amount) external {
        balances[msg.sender] -= amount;
        (bool ok,) = msg.sender.call{value: amount}("");
        require(ok, "send failed");
    }

    function setFee(uint256 newFee) external {
        feeBps = newFee;
    }

    function setOwner(address next) external onlyOwner {
        require(next != address(0), "zero");
        owner = next;
    }

    function enter() external payable {
        require(msg.value == 0.1 ether, "ticket is 0.1");
        players.push(msg.sender);
    }

    function draw() external onlyOwner {
        uint256 i = uint256(keccak256(abi.encode(block.timestamp, block.prevrandao))) % players.length;
        address winner = players[i];
        delete players;
        payable(winner).transfer(0.1 ether);
    }
}
