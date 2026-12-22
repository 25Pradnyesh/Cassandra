// Clean control written for Sentinel. Counterpart of front running: a copied answer is useless because commitments bind the sender and must age 20 blocks.
pragma solidity ^0.4.24;

contract Puzzle {
    bytes32 public answerHash;
    bool public solved;
    mapping(address => bytes32) public commitments;
    mapping(address => uint) public committedAt;

    constructor(bytes32 hash) public payable {
        answerHash = hash;
    }

    function commit(bytes32 commitment) public {
        commitments[msg.sender] = commitment;
        committedAt[msg.sender] = block.number;
    }

    function reveal(bytes32 answer, bytes32 salt) public {
        require(!solved && committedAt[msg.sender] != 0);
        require(block.number > committedAt[msg.sender] + 20);
        require(commitments[msg.sender] == keccak256(abi.encodePacked(answer, salt, msg.sender)));
        require(keccak256(abi.encodePacked(answer)) == answerHash);
        solved = true;
        msg.sender.transfer(address(this).balance);
    }
}
