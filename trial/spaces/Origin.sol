// SPDX-License-Identifier: MIT
pragma solidity 0.8.28;

import "@trial lib/Base.sol";

contract Origin is Base {
    function checkOrigin() external view {
        require(tx.origin == address(1));
    }
}
