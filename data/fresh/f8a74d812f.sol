// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract CoinToss {
    uint256 public constant STAKE = 0.1 ether;

    receive() external payable {}

    function toss(bool guess) external payable {
        require(msg.value == STAKE, "stake");
        bool side = uint256(keccak256(abi.encode(blockhash(block.number - 1), msg.sender))) % 2 == 0;
        if (side == guess && address(this).balance >= 2 * STAKE) {
            payable(msg.sender).transfer(2 * STAKE);
        }
    }
}
