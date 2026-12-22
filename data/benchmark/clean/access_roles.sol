// Clean control written for Sentinel. Counterpart of access control: every write checks msg.sender against a role only the owner grants.
pragma solidity ^0.4.24;

contract Settings {
    address public owner;
    mapping(address => bool) public editors;
    mapping(bytes32 => uint) public values;

    constructor() public {
        owner = msg.sender;
    }

    function setEditor(address account, bool allowed) public {
        require(msg.sender == owner);
        editors[account] = allowed;
    }

    function setValue(bytes32 key, uint value) public {
        require(editors[msg.sender]);
        values[key] = value;
    }
}
