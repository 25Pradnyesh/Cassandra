pragma solidity 0.4.25;

contract Vault {
    mapping(address => uint256) private balances;

    function deposit() public payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() public {
        uint256 balance = balances[msg.sender];
        require(balance != 0);
        require(msg.sender.call.value(balance)());
        balances[msg.sender] = 0;
    }
}
