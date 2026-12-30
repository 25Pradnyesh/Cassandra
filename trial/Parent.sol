pragma solidity 0.4.25;

contract Parent {
    uint256 internal value;

    function readValue() external view returns (uint256) {
        return value;
    }
}
