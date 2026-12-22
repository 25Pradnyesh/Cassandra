// Clean control written for Sentinel. Counterpart of the uninitialized storage pointers in class other: the struct reference points at the sender's own slot.
pragma solidity ^0.4.24;

contract Profiles {
    struct Profile {
        bytes32 name;
        uint updates;
    }

    mapping(address => Profile) public profiles;

    function setName(bytes32 name) public {
        Profile storage profile = profiles[msg.sender];
        profile.name = name;
        if (profile.updates < 1000000) {
            profile.updates++;
        }
    }
}
