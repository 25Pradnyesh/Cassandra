# Agent 1 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract -> deposit -> withdraw -> receive() calls withdraw again -> balances[attacker] is still the full amount -> contract ETH is drained
proof: Code order is `uint256 amount = balances[msg.sender]; (bool ok,) = msg.sender.call{value: amount}(""); require(ok, ...); balances[msg.sender] = 0;`. Others hold 10 ETH and the attacker deposits 1 ETH, so the contract holds 11 ETH. receive() re-enters withdraw() while the contract balance is >= 1 ETH. The 11 calls each send 1 ETH. The attacker gets 11 ETH for a 1 ETH deposit. Each frame then writes 0 and nothing reverts. The same stale balance also lets receive() call withdrawSafely(1 ether).
description: The function sends ETH before it clears the balance, so an attacker calls it again and takes the ETH of other users.
fix: Set `balances[msg.sender] = 0;` before the external call.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: N users call enter (0.1 ETH each) -> owner calls draw -> winner gets 0.1 ETH -> players is deleted -> (N-1) * 0.1 ETH stays with no accounting entry
proof: `delete players; payable(winner).transfer(0.1 ether);`. With 5 players the contract receives 0.5 ETH, pays 0.1 ETH and keeps 0.4 ETH. No balances entry and no function gives this 0.4 ETH to any account. Only the reentrancy in withdraw can move it.
description: The draw pays only one ticket price, so the other ticket payments stay in the contract and no user can get them by a normal call.
fix: Compute `uint256 prize = players.length * 0.1 ether;` before `delete players`, then transfer `prize`. If the contract must keep a fee, add a function that withdraws it.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop | group_key: Treasury | draw | unbounded-loop
code_smells: `delete players` clears every slot, enter has no player limit, and no other function shrinks players. At about 5,000 gas per slot, 6,000 players need about 30M gas.
description: A long player list can make draw exceed the block gas limit; the cost of about 600 ETH and the exact gas are not tested.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: setFee has no onlyOwner and no upper limit. No code in this contract reads feeBps.
description: Any caller can set feeBps to any value; we found no code that uses the value to move funds.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The index comes from `keccak256(abi.encode(block.timestamp, block.prevrandao))`, and only the owner calls draw.
description: The owner or a block proposer can select the block, and thus the winner; we did not test how much control they have.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `transfer` gives the winner 2,300 gas, and a revert restores the player list.
description: A winner contract that rejects ETH makes that draw fail; a draw in a later block can select a different player.

Math checks with no issue: the modulo bias in draw is negligible. Arithmetic is checked, and withdrawSafely lowers the balance before the call. With no players, draw reverts on modulo by zero, which has no effect on funds.

I did not run a PoC and did not edit any file. All proofs come from a reading of the bundle source only.
# Agent 2 report

Access control pass on `D:/Cassandra/.swarm/pashov/run/src/Treasury.sol`: 3 findings, 3 leads. Traces come from reading the code; I did not execute a PoC.

**Permission map**
- `owner` is set in the constructor.
- `onlyOwner` guards `setOwner` and `draw`.
- `setFee` has no guard.
- `deposit`, `withdraw`, `withdrawSafely` and `enter` are public by design.
- There is no initializer, proxy or delegatecall.

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract → deposit → withdraw → receive() → withdraw again → balance is still set → contract ETH sent to attacker
proof: Alice deposits 5 ether, three players pay 0.3 ether in total, and the attacker deposits 1 ether, so the contract holds 6.3 ether. Line 28 sends 1 ether before line 30 sets `balances[msg.sender] = 0`. `receive()` calls `withdraw()` again while `address(this).balance >= 1 ether`. The attacker receives 6 ether for a 1 ether deposit. A smaller deposit that divides the balance takes all of it. A re-entry into `withdrawSafely(amount)` also pays the same balance a second time.
guard_gap: `withdrawSafely` lowers the balance (line 34) before the call, and `withdraw` lowers it after the call.
description: The `withdraw` function sends ETH before it clears the balance, so a reentrant caller takes the deposits of other users.
fix: In `withdraw`, set `balances[msg.sender] = 0;` before the `call`.

FINDING | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
path: any caller → setFee(newFee) → feeBps overwritten
proof: `feeBps` starts at 100. An address that is not the owner calls `setFee(type(uint256).max)` and the call succeeds, so `feeBps == type(uint256).max`. No code in this repo reads `feeBps` (grep), so no funds move today. The impact applies to an off-chain reader or a later consumer.
guard_gap: `setOwner` (line 43) has `onlyOwner`, and `setFee` (line 39) does not.
description: Any caller can set `feeBps` to any value, because `setFee` does not check the caller.
fix: Add `onlyOwner` to `setFee`.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: n players → enter (0.1 ether each) → owner → draw → 0.1 ether paid → players deleted → (n-1) × 0.1 ether stays
proof: Ten players call `enter`, so the contract receives 1 ether. `draw` pays `0.1 ether` to one winner (line 57) and deletes `players`. The other 0.9 ether is in no `balances` entry, and no function can send it out. The only way to take it is the `withdraw` reentrancy.
description: The `draw` function pays only one ticket price, so the other ticket payments stay in the contract forever.
fix: Before `delete players`, compute `uint256 prize = players.length * 0.1 ether;` and send `prize` to the winner.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The winner index is `keccak256(block.timestamp, block.prevrandao) % players.length`, and both inputs are known inside the transaction.
description: The owner can compute the winner before the call and choose a block that favors one entry; we did not build the owner-contract path.

LEAD | contract: Treasury | function: draw | bug_class: dos-reverting-recipient | group_key: Treasury | draw | dos-reverting-recipient
code_smells: `draw` pushes the prize with `transfer` (2300 gas) to a player, and `players` is cleared only when the transfer succeeds.
description: A contract player that rejects ETH makes `draw` revert when selected; a permanent block needs every ticket to belong to such players.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop | group_key: Treasury | draw | unbounded-loop
code_smells: `players` has no maximum length, and `delete players` clears each slot in one transaction.
description: Many entries can make `draw` exceed the block gas limit; we did not measure the count, and each entry costs 0.1 ether.

Skipped: execution of the traces, and a search for consumers outside this repo. I changed no files.
# Agent 3 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract deposit() -> withdraw() -> receive() calls withdraw() again while balances[attacker] is unchanged -> repeats until the Treasury holds less than the deposit
proof: Victims deposit 9 ETH and the attacker deposits 1 ETH, so the contract holds 10 ETH. `msg.sender.call{value: amount}("")` runs before `balances[msg.sender] = 0`. Ten nested calls each send 1 ETH. The attacker receives 10 ETH, a 9 ETH profit for the cost of gas. A second path gives 2 ETH for 1 ETH: withdraw() sends 1 ETH, receive() calls withdrawSafely(1 ether), the balance goes to 0 and sends 1 more ETH, then withdraw() writes 0.
description: The `withdraw` function sends ETH before it clears the balance, so a reentrant caller takes the deposits of other users.
fix: Set `balances[msg.sender] = 0` before the external call in `withdraw`.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: N users call enter() -> owner calls draw() -> winner gets 0.1 ether -> `delete players` -> the other (N-1) * 0.1 ether stays in the contract
proof: 10 players pay 0.1 ETH each, 1 ETH in total. `payable(winner).transfer(0.1 ether)` pays 0.1 ETH and `delete players` removes every entry. 0.9 ETH remains. It is not in `balances`, and no function can send it. The loss grows by (N-1) * 0.1 ETH in each round. Ten winning draws cannot recover it, because each draw needs a new 0.1 ETH ticket.
description: The `draw` function pays one ticket price and removes all players, so the other ticket payments stay in the contract forever.
fix: Pay the winner `players.length * 0.1 ether`, computed before `delete players`.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-dos | group_key: Treasury | draw | push-payment-dos
code_smells: `draw` pushes the prize with `transfer` (2300 gas). A winner contract that reverts, or a smart wallet that needs more gas, makes the whole call revert.
description: A player who rejects ETH makes `draw` revert when selected. A later block can select another player, so we did not prove a permanent block.
fix: Record the prize for the winner and let the winner withdraw it.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop | group_key: Treasury | draw | unbounded-loop
code_smells: `players` has no size limit, and `delete players` clears every slot in one call (about 5,000 gas for each entry).
description: An attacker who adds about 6,000 entries can push `draw` over the block gas limit. The attacker must lock about 600 ETH.
fix: Set a maximum number of players for each round, or track rounds by an index instead of `delete`.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The winner index comes from `block.timestamp` and `block.prevrandao`. The owner selects the block, and a block proposer influences the values.
description: The owner or a block proposer can influence which player wins. The prize equals one ticket today, so we did not prove a profit.
fix: Use a verifiable random source such as Chainlink VRF.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `setFee` has no `onlyOwner` and no upper limit. No function reads `feeBps`.
description: Any caller can change `feeBps`, but no value flow uses it, so we did not find a loss.
fix: Add `onlyOwner` and a maximum to `setFee`, or remove the fee variable.

Not checked: I wrote no PoC and ran no test. All traces come from reading the source in the bundle.
# Agent 4 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract -> deposit() -> withdraw() -> receive() calls withdraw() again before balances[attacker] = 0 -> repeats until the contract has no ETH
input: msg.value = 1 ether on deposit; a receive() that re-enters while address(this).balance >= 1 ether
assumption: the recipient does not call back before `balances[msg.sender] = 0;` executes
proof: Victim deposits 9 ether, attacker deposits 1 ether, so the contract holds 10 ether. `uint256 amount = balances[msg.sender];` reads 1 ether, then `msg.sender.call{value: amount}("")` runs before `balances[msg.sender] = 0;`. Each nested call reads 1 ether again. Ten calls send 10 ether, and each frame then writes 0 without underflow. The same window permits a cross-function call: in receive(), withdrawSafely(1 ether) passes because the balance is still 1 ether, so the attacker gets 2 ether for a 1 ether deposit. This also takes the ticket ETH from enter().
description: `withdraw` sends ETH before it clears the balance, so an attacker calls back and takes the ETH of other users.
fix: Set `balances[msg.sender] = 0;` before the external call in `withdraw`.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: players call enter() n times -> owner calls draw() -> winner gets 0.1 ether -> delete players -> (n-1) * 0.1 ether has no exit
input: any set of 2 or more ticket entries
assumption: the prize of one draw equals the ETH that the draw collects
proof: 10 players each send 0.1 ether, so the contract receives 1 ether. `delete players;` then `payable(winner).transfer(0.1 ether);` pays 0.1 ether only. `enter` does not credit `balances`, and no function can send the other 0.9 ether. The next draw starts with an empty array and again pays only 0.1 ether.
description: `draw` pays only one ticket price to the winner, so the other ticket ETH stays in the contract forever.
fix: Record the pot of the current round in `enter`, pay the full pot in `draw`, then reset the pot.

FINDING | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
path: block builder sees the draw() transaction -> computes keccak256(timestamp, prevrandao) for its own block -> places enter() calls before draw() to change players.length -> index selects its own entry
input: the number of enter() calls that the builder places before draw(); the block in which the builder includes draw()
assumption: nobody knows the random value or can change the player list when draw() executes
proof: `i = uint256(keccak256(abi.encode(block.timestamp, block.prevrandao))) % players.length;` uses two values that the builder knows. Example: the hash is h and 10 players exist. The builder looks for k such that h % (10 + k) >= 10, which is an index of one of its k new tickets. It includes draw() only when such a k exists. The owner can also choose the block to favour one index.
description: A block builder can predict the random value and add tickets before `draw`, so the builder wins the prize.
fix: Use a verifiable random function, and close entries before the contract requests the random number.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop | group_key: Treasury | draw | unbounded-loop
code_smells: `players` has no maximum length, and `delete players;` clears every slot in one transaction. At about 5,000 gas for each slot, a few thousand entries exceed the gas limit of one transaction. No other function shortens the array.
description: Too many entries can make `draw` fail forever. We did not measure the limit, and each entry costs 0.1 ether.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `payable(winner).transfer(0.1 ether);` gives 2300 gas. A winner contract that rejects ETH makes all of `draw` revert, including `delete players;`. The owner can retry in a later block, which gives a different index.
description: A winner contract that rejects ETH makes `draw` fail. It blocks every draw only if every entry belongs to such contracts.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `function setFee(uint256 newFee) external` has no `onlyOwner` and no upper limit. No function in the in-scope source reads `feeBps`.
description: Any caller can change `feeBps`. We found no code that uses the value, so we found no loss of funds today.
# Agent 5 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract deposit() -> withdraw() -> call to attacker while balances[attacker] is unchanged -> receive() calls withdraw() again -> all ETH leaves
proof: Users hold 9 ETH and the attacker deposits 1 ETH, so the balance is 10 ETH and equals sum(balances). `msg.sender.call{value: amount}("")` runs before `balances[msg.sender] = 0`. receive() calls withdraw() again until the balance is 0, so 10 calls send 10 ETH. Each frame then assigns 0, so nothing underflows. The contract holds 0 ETH and still records 9 ETH owed. Ticket ETH from enter() shares the balance, so it leaves too. A second route: receive() calls withdrawSafely(1 ether) during withdraw(), which takes 2 ETH for a 1 ETH deposit.
invariant: address(this).balance >= sum(balances) + 0.1 ether * players.length
violation_path: deposit{value:1 ether}() -> withdraw() -> [receive: withdraw()] x9
description: An attacker takes all the ETH, because `withdraw` sends ETH before it sets the balance to zero.
fix: Set `balances[msg.sender] = 0;` before the external call.

FINDING | contract: Treasury | function: draw | bug_class: stranded-ticket-funds | group_key: Treasury | draw | stranded-ticket-funds
path: enter() x N -> owner calls draw() -> one winner gets 0.1 ether -> `delete players` -> (N-1) * 0.1 ether stays with no exit
proof: 3 players call enter(), so the contract receives 0.3 ether. draw() runs `delete players;` and `payable(winner).transfer(0.1 ether)`. The remaining 0.2 ether is not in `balances`, and no function sends it. The owner has no sweep function. The two losers cannot reclaim it. Only the reentrancy in `withdraw` can move it.
invariant: ticket ETH held = 0.1 ether * players.length
violation_path: enter{value:0.1 ether}() x3 -> draw(). Before: 0.3 ether held, players.length 3. After: 0.2 ether held, players.length 0.
description: Players lose all ticket ETH except one ticket, because `draw` pays 0.1 ether and no function sends the rest.
fix: Cache `uint256 prize = players.length * 0.1 ether;` before `delete players`, and pay `prize` to the winner.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The winner index is `keccak256(abi.encode(block.timestamp, block.prevrandao)) % players.length`. Both inputs are known in the block that runs `draw`. Only the owner calls `draw`, so the owner can choose the block, or call through a contract that reverts on an unwanted winner. That second route needs `owner` to be a contract.
description: The owner or the block proposer can influence the winner; we did not prove a path for an ordinary caller.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop-gas | group_key: Treasury | draw | unbounded-loop-gas
code_smells: `delete players` clears every slot in one transaction, and `enter` sets no limit on `players.length`. At about 5,000 gas for each slot, about 6,000 entries (600 ether of tickets) reach a 30M gas block. The gas figure is an estimate that we did not measure.
description: With enough entries, `draw` exceeds the block gas limit and fails forever; the attacker must lock the ticket ETH to do this.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `payable(winner).transfer(0.1 ether)` forwards only 2,300 gas. A winner contract that rejects ETH reverts the whole `draw`. A later block can select a different winner, so the block is not permanent unless every entry rejects ETH.
description: A winner contract that rejects ETH makes `draw` revert, so the owner must call `draw` again in a later block.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `setFee` has no `onlyOwner` modifier and no upper limit. No function in scope reads `feeBps`, so we found no loss of funds.
description: Any caller can set `feeBps` to any value, but no code in scope uses the value.
# Agent 6 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract -> deposit(1 ether) -> withdraw() -> receive() calls withdraw() again while balances[attacker] == 1 ether -> repeats -> takes other users' ETH and the ticket ETH
proof: Victim deposits 10 ether and the attacker deposits 1 ether, so the contract holds 11 ether. `msg.sender.call{value: amount}("")` runs before `balances[msg.sender] = 0`. Each nested withdraw() reads amount = 1 ether. 11 nested calls send 11 ether. Each frame then writes 0, so nothing underflows. A second path also works: receive() calls withdrawSafely(1 ether) during withdraw(), so 1 deposit pays 2 ether.
description: An attacker can take all the ETH, because `withdraw` sends the ETH before it sets the balance to zero.
fix: Set `balances[msg.sender] = 0` before the call.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: 10 callers -> enter() with 0.1 ether each -> owner calls draw() -> winner gets 0.1 ether -> `delete players` -> 0.9 ether stays in the contract
proof: `enter` adds 0.1 ether per ticket. `draw` sends the constant `transfer(0.1 ether)` for any `players.length`. The surplus is (n-1) * 0.1 ether. No in-scope function pays it out: withdraw and withdrawSafely pay only `balances`, and enter() does not credit `balances`.
description: The winner gets only one ticket price, and the other ticket ETH stays in the contract forever.
fix: Pay the winner the ticket price times `players.length`, and calculate that value before `delete players`.

FINDING | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
path: owner contract -> enter() -> draw() inside a wrapper that reverts unless the winner is the wrapper -> retries in later blocks until it wins
proof: `i = uint256(keccak256(abi.encode(block.timestamp, block.prevrandao))) % players.length`. Both inputs are known inside the transaction, so a contract can calculate `i` before it acts. If the owner is a contract (`setOwner` allows this), it calls draw() and then runs `require(address(this).balance > before)`. With 1 owner ticket in 10, about 10 blocks give the owner the win. The other 9 entrants cannot win. A block proposer can also influence the two inputs.
description: The owner can choose the winner, because `draw` uses block values that the owner can read before the draw completes.
fix: Use a verifiable random function or a commit-reveal scheme for the winner index.

FINDING | contract: Treasury | function: draw | bug_class: unbounded-loop-gas | group_key: Treasury | draw | unbounded-loop-gas
path: callers -> enter() many times -> `players` grows without a limit -> draw() -> `delete players` needs more gas than one transaction permits -> every draw reverts
proof: `delete players` writes zero to each used slot, at about 5,000 gas per cold slot. A transaction cap of 16,777,216 gas (EIP-7825) permits about 3,300 entries, which cost about 330 ether in tickets. A 30,000,000 gas limit permits about 6,000 entries (600 ether). Normal use can also reach this size. No function removes entries, so the state is permanent. These gas figures are calculated, not measured.
description: A large number of tickets makes `draw` fail forever, because `delete players` clears every entry in one transaction.
fix: Limit the number of entries in each round, or start a new round with a new mapping key instead of `delete players`.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `setFee` has no `onlyOwner` and no upper limit. No in-scope code reads `feeBps`.
description: Any caller can set `feeBps` to any value. We did not find code that uses the value to move ETH.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `payable(winner).transfer(0.1 ether)` gives 2,300 gas, and a failure reverts the whole draw. The owner can try again in a later block, so the block on draws is permanent only if every entry rejects ETH.
description: A winner contract that rejects ETH makes `draw` revert. We did not show that this state blocks the draw permanently.

# Agent 7 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract → deposit() → withdraw() → receive() calls withdraw() again → balances[attacker] is still unchanged → ETH of other users leaves the contract
proof: Other users hold 9 ETH and the attacker deposits 1 ETH, so the contract holds 10 ETH. `msg.sender.call{value: amount}("")` runs before `balances[msg.sender] = 0`. Each nested call reads `amount = 1 ether` and sends 1 ETH. The attacker re-enters while `address(this).balance >= 1 ether`, which gives 10 sends. Each frame then writes 0, so nothing underflows or reverts. The attacker gets 10 ETH for 1 ETH. The ETH from `enter()` tickets is in the same balance, so it leaves too. A re-entry through `withdrawSafely(1 ether)` also pays the same deposit a second time.
assumption: balances[msg.sender] is current while the external call runs.
violation: The attacker reads the old balance again from inside the call.
description: The withdraw function sends ETH before it clears the balance, so a reentrant caller takes the ETH of other users.
fix: Set `balances[msg.sender] = 0` before the external call.

FINDING | contract: Treasury | function: draw | bug_class: stranded-ticket-funds | group_key: Treasury | draw | stranded-ticket-funds
path: N players → enter() with 0.1 ETH each → owner calls draw() → winner gets 0.1 ETH → delete players → (N-1) * 0.1 ETH stays with no exit
proof: Three players pay 0.3 ETH. `draw()` runs `payable(winner).transfer(0.1 ether)` and `delete players`. 0.2 ETH stays in the contract. `enter()` does not credit `balances`, so `withdraw()` and `withdrawSafely()` cannot pay it. No other function sends ETH. A later round pays only 0.1 ETH again, so the stranded amount only grows. Only the reentrancy bug in `withdraw` can take this ETH out.
assumption: The fixed prize of 0.1 ether equals the ETH that the round collected.
violation: Enter two or more tickets in one round.
description: The draw function pays only one ticket price, so the other ticket payments stay in the contract forever.
fix: Pay the winner `players.length * 0.1 ether`, and read the length before `delete players`.

LEAD | contract: Treasury | function: draw | bug_class: predictable-randomness | group_key: Treasury | draw | predictable-randomness
code_smells: The index is `keccak256(abi.encode(block.timestamp, block.prevrandao)) % players.length`. Both inputs are known before the block that runs `draw()`. A player who sees the pending `draw` transaction can call `enter()` first and change `players.length` to move the index to their own ticket.
description: A player can predict the index and change it with more tickets; the fixed 0.1 ether prize gives no profit today.
note: This becomes a FINDING if the prize changes to the full pot, as the stranded-funds fix proposes. Fix the two together: use a verifiable random source and close entries before the draw.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `payable(winner).transfer(0.1 ether)` gives 2300 gas. A winner contract that needs more gas, or that rejects ETH, makes `draw` revert. `players` stays as it was.
description: A winner contract that rejects ETH makes the draw revert, and the owner must try again in a later block.
note: The block is permanent only if every ticket belongs to such a contract.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-array-delete | group_key: Treasury | draw | unbounded-array-delete
code_smells: `delete players` clears one slot for each ticket, and `enter()` sets no limit. At about 5,000 gas for each slot, some thousands of tickets exceed the block gas limit.
description: Many tickets can make the draw exceed the block gas limit, and each ticket costs the attacker 0.1 ether.
note: I did not measure the exact ticket count.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `setFee` has no `onlyOwner` and no limit on `newFee`. No function in the source reads `feeBps`.
description: Any caller can set `feeBps` to any value, but no code in this contract reads the value today.
note: This becomes a FINDING if an integrator or a later version charges `feeBps`.

Not checked: I wrote and ran no PoC. All results come from reading the source in the bundle.
# Agent 8 report

I traced these by reading `src/Treasury.sol` in the bundle. I did not compile or run anything, and I changed no files.

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract -> deposit -> withdraw -> receive() calls withdraw again -> balances still unchanged -> repeated payout -> other users' ETH and ticket ETH drained
proof: Victim deposits 9 ETH and attacker deposits 1 ETH, so the contract holds 10 ETH. `withdraw()` reads amount = 1 ETH and runs `msg.sender.call{value: amount}("")` before `balances[msg.sender] = 0`. `receive()` calls `withdraw()` again while the contract holds at least 1 ETH. It makes 10 payouts of 1 ETH. Every frame then writes 0, so nothing underflows or reverts. The attacker gets 10 ETH for 1 ETH.
pair_or_branch: withdraw / withdrawSafely
asymmetry: `withdrawSafely` lowers `balances` before the call (`balances[msg.sender] -= amount;`). `withdraw` writes `balances[msg.sender] = 0` after the call.
description: `withdraw` sends ETH before it clears the balance, so a reentrant caller takes the ETH of other users.
fix: Move `balances[msg.sender] = 0;` above the external call in `withdraw`.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: N players -> enter (0.1 ETH each) -> owner draw -> one 0.1 ETH transfer -> delete players -> (N-1) * 0.1 ETH stays with no accounting
proof: Ten calls to `enter()` add 1 ETH. `draw()` runs `delete players;` and `payable(winner).transfer(0.1 ether)`. 0.9 ETH stays. No `balances` entry records it, and no function lets the owner or a player withdraw it. It can leave only through the `withdraw` reentrancy.
pair_or_branch: enter / draw
asymmetry: `enter` takes 0.1 ether for each entry, but `draw` removes all entries and pays 0.1 ether once.
description: `draw` pays one ticket price and removes all entries, so the other ticket ETH stays in the contract with no owner.
fix: In `draw`, set `uint256 prize = players.length * 0.1 ether;` before `delete players;` and pay `prize` (this assumes the winner takes the full pot).

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `setOwner` has `onlyOwner`, but `setFee` has no modifier and no upper limit. No function in scope reads `feeBps`.
description: Any caller can set `feeBps` to any value. No function reads `feeBps`, so we found no loss of ETH today.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The index is `keccak256(abi.encode(block.timestamp, block.prevrandao)) % players.length`. The owner chooses the block for the call. The block proposer knows both inputs.
description: The owner can send `draw` only in a block that selects a chosen player. We did not prove a profit beyond one 0.1 ETH prize.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-revert | group_key: Treasury | draw | push-payment-revert
code_smells: `transfer` gives 2300 gas. A winner contract that needs more gas, or rejects ETH, makes `draw` revert. `delete players` also has no size limit.
description: A winner contract can make `draw` revert in one block. A later block can select a different player, so we found no permanent block.

Skipped: no proof-of-concept run. The `draw` fix assumes a winner-takes-all raffle, which the source does not state.
# Agent 9 report

FINDING | contract: Treasury | function: withdraw | bug_class: reentrancy | group_key: Treasury | withdraw | reentrancy
path: attacker contract → deposit() → withdraw() → msg.sender.call runs while balances[attacker] is still full → receive() re-enters withdraw() or withdrawSafely() → contract ETH is drained, including other deposits and lottery tickets
boundary: `msg.sender.call{value: amount}("")` in withdraw
assumption: the receiver only accepts ETH and does not call back before `balances[msg.sender] = 0`
actual: the receiver gets all remaining gas and calls back while its balance is unchanged
proof: |
  Others hold 9 ETH in the contract. The attacker calls deposit{value: 1 ether}(), so the contract holds 10 ETH.
  The attacker calls withdraw(). Its receive() is `if (address(treasury).balance >= 1 ether) treasury.withdraw();`
  Each of the 10 frames reads amount = 1 ETH and sends 1 ETH.
  Each frame then writes 0, with no subtraction, so nothing underflows or reverts.
  Result: the attacker receives 10 ETH for a 1 ETH deposit.
  Cross-function variant: receive() calls withdrawSafely(1 ether) once. 1e18 - 1e18 passes, and the attacker receives 2 ETH for 1 ETH.
description: The function sends ETH before it clears the balance, so an attacker calls back and takes the deposits of other users.
fix: Set `balances[msg.sender] = 0` before the external call.

FINDING | contract: Treasury | function: draw | bug_class: locked-funds | group_key: Treasury | draw | locked-funds
path: N players → enter() with 0.1 ether each → owner calls draw() → one player receives 0.1 ether → `delete players` → (N-1) * 0.1 ether stays with no exit
boundary: payable enter() and `payable(winner).transfer(0.1 ether)` in draw
assumption: the ticket ETH that enter() receives goes back out through the lottery
actual: draw sends the price of one ticket only. enter() does not credit `balances`, and no other function sends the rest.
proof: |
  10 players call enter{value: 0.1 ether}(), so the contract receives 1 ETH.
  draw() sends 0.1 ETH to one winner and deletes all 10 entries.
  0.9 ETH remains. withdraw and withdrawSafely pay only `balances[msg.sender]`, which only deposit() increases.
  The owner has no sweep function. Only the reentrancy in withdraw can take this ETH.
description: The function pays one ticket price and deletes all entries, so the contract keeps the other ticket ETH forever.
fix: Send the whole ticket pot to the winner, `0.1 ether * players.length`, computed before `delete players`.

LEAD | contract: Treasury | function: setFee | bug_class: missing-access-control | group_key: Treasury | setFee | missing-access-control
code_smells: `function setFee(uint256 newFee) external` has no onlyOwner and no upper limit. `feeBps` is never read in the contract.
description: Any caller can set `feeBps` to any value; we found no code in scope that reads it, so no fund loss is proven.

LEAD | contract: Treasury | function: draw | bug_class: weak-randomness | group_key: Treasury | draw | weak-randomness
code_smells: The winner index is `keccak256(abi.encode(block.timestamp, block.prevrandao)) % players.length`. Both values are known inside the block. The owner picks the block, a block proposer can influence the values, and anyone can change `players.length` with enter() before the draw lands. The prize equals one ticket price, so we did not find a way for an outside player to profit.
description: The owner or a block proposer can influence who wins, because the draw uses only block values.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-loop | group_key: Treasury | draw | unbounded-loop
code_smells: `delete players` clears every slot in one transaction, enter() has no limit on entries, and no other function shrinks the array. At about 5,000 gas per slot, a few thousand entries reach a 16.7M transaction gas limit, at a cost of hundreds of ETH. We did not measure the exact count or confirm the limit on the target chain.
description: An attacker who adds enough entries makes `draw` run out of gas for every call, but the entries cost much ETH.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-dos | group_key: Treasury | draw | push-payment-dos
code_smells: `payable(winner).transfer(0.1 ether)` forwards only 2,300 gas. A winner contract that rejects ETH, or needs more gas, reverts the whole draw. A later block can pick another player, so the block is permanent only if all entries reject ETH.
description: A winner contract that needs more than 2,300 gas never receives the prize, and each draw that picks it reverts.

# Agent 10 report

FINDING | contract: Treasury | function: draw | bug_class: stranded-lottery-pot | group_key: Treasury | draw | stranded-lottery-pot
seam: boundary×invariant (the books balance at players.length == 1 and fail at players.length > 1)
path: n players call enter() with 0.1 ether each → owner calls draw() → one winner gets 0.1 ether → delete players → (n-1) * 0.1 ether stays in the contract with no record
proof: Alice, Bob and Carol call enter(), so the contract receives 0.3 ether and players.length == 3. draw() runs `payable(winner).transfer(0.1 ether)` and `delete players`. 0.2 ether remains. enter() never writes balances, so the two losers and the winner have balances == 0, and withdraw() and withdrawSafely() give them nothing. No owner function moves this ETH. Only the separate reentrancy defect in withdraw() can take it. With n = 100, the winner gets 0.1 ether and 9.9 ether stays. The violated property is: ETH that enter() receives for a round equals the ETH that draw() pays or records.
description: draw() pays only 0.1 ether, whatever the number of players, so the other tickets stay in the contract with no correct way out.
fix: Compute the prize as `players.length * 0.1 ether` before `delete players`, and pay that amount to the winner.
```solidity
uint256 prize = players.length * 0.1 ether;
delete players;
payable(winner).transfer(prize);
```

LEAD | contract: Treasury | function: draw | bug_class: unbounded-array-delete | group_key: Treasury | draw | unbounded-array-delete
seam: boundary×invariant (a large players.length breaks the property that the owner can always finish a round)
code_smells: enter() sets no cap on players. draw() runs `delete players`, which writes zero to every slot. No other function removes players.
description: A very large players array can make draw() exceed the block gas limit; we did not measure the number of entries that this needs.

# Agent 11 report

FINDING | contract: Treasury | function: draw | bug_class: locked-ticket-funds | group_key: Treasury | draw | locked-ticket-funds
seam: economics×asymmetry
actor: any entrant, through the paired functions `enter` and `draw`; the owner triggers the loss with a normal call to `draw`
path: N users call enter() and pay 0.1 ether each → owner calls draw() → `delete players` erases all N entries → one winner gets 0.1 ether → (N-1) × 0.1 ether stays in the contract, with no function that pays it out
proof: Traced by hand, not run. Alice, Bob and Carol each call `enter{value: 0.1 ether}()`, so the contract holds 0.3 ether.
- `draw()` runs `delete players;` and then `payable(winner).transfer(0.1 ether);`.
- The winner's net result is 0 and the two other entrants each lose 0.1 ether.
- 0.2 ether remains. `balances` never records it, and `withdraw` and `withdrawSafely` pay only from `balances[msg.sender]`.
- The deleted array means a later `draw` cannot pay these entrants. A later round also pays only 0.1 ether.
description: `draw` pays only one ticket price and erases all entries, so the other entrants' ether stays locked in the contract.
fix: Pay the full pot: compute `uint256 prize = players.length * 0.1 ether;` before `delete players;`, then send `prize` to the winner.
note: This fix makes the first LEAD below profitable, so fix the winner selection at the same time.

LEAD | contract: Treasury | function: draw | bug_class: owner-timed-winner | group_key: Treasury | draw | owner-timed-winner
code_smells: `onlyOwner` chooses the block of the draw, and the index comes from `block.timestamp` and `block.prevrandao`, which the caller can read first. The owner can call `draw` through a contract that reverts unless the index selects the owner's ticket.
description: The owner can choose the winner by timing, but the prize equals one ticket, so we found no profit for the owner today.

LEAD | contract: Treasury | function: draw | bug_class: contract-winner-cannot-receive | group_key: Treasury | draw | contract-winner-cannot-receive
code_smells: `payable(winner).transfer(0.1 ether)` gives the winner 2300 gas. `enter` accepts any contract. A winner whose `receive` needs more gas makes `draw` revert, and the owner draws again in a later block until another entrant wins.
description: A contract wallet can pay for a ticket but never receive the prize, although we did not test a specific wallet.

# Agent 12 report

FINDING | contract: Treasury | function: draw | bug_class: lottery-pot-locked | group_key: Treasury | draw | lottery-pot-locked
seam: execution×first-principles (periphery: `transfer`)
path: enter() x n -> draw() -> `delete players` -> `transfer(0.1 ether)` -> (n-1)*0.1 ETH stays in the contract, and no record says who paid it
trace: 10 addresses each call enter() with 0.1 ether, so the pot is 1 ETH -> owner calls draw() -> winner gets 0.1 ether -> `players.length == 0`
violated_principle: a lottery pays the ticket pot to the winner. Here the winner receives only the price of one ticket.
proof: `players.push(msg.sender); ... delete players; payable(winner).transfer(0.1 ether);`. After the trace above, 0.9 ETH belongs to no `balances[...]` entry and to no player. `withdraw` and `withdrawSafely` pay only `balances` credits, and no other function sends ETH. The only way out is the separate reentrancy in `withdraw`, which gives the ETH to an attacker.
description: `draw` pays only one ticket price to the winner and deletes all entries, so the other ticket money stays in the contract forever.
fix: Pay the winner the full pot with `uint256 prize = players.length * 0.1 ether;` before `delete players`.

```diff
+        uint256 prize = players.length * 0.1 ether;
         delete players;
-        payable(winner).transfer(0.1 ether);
+        payable(winner).transfer(prize);
```
Note: a full-pot prize makes the weak randomness in `draw` profitable to exploit, so fix both together.

LEAD | contract: Treasury | function: draw | bug_class: push-payment-blocks-draw | group_key: Treasury | draw | push-payment-blocks-draw
code_smells: `payable(winner).transfer(0.1 ether)` gives the winner 2300 gas. A revert also undoes `delete players`. No function removes an entry.
description: A winner contract that rejects ETH makes `draw` revert. We did not prove a permanent block, because a later block can select another player.

LEAD | contract: Treasury | function: draw | bug_class: unbounded-array-delete | group_key: Treasury | draw | unbounded-array-delete
code_smells: `enter` has no entry cap, and `delete players` clears each slot in one transaction. The estimate is about 5,000 gas per slot, so a few thousand entries (hundreds of ETH) exceed one transaction. This is not measured.
description: A large `players` array can make `draw` exceed the gas limit for every call. The entries cost 0.1 ETH each, so an attack is expensive.

Scope notes:
- I did not report the single-lens bugs that I saw: reentrancy in `withdraw`, no access control on `setFee` (`feeBps` is never read) and predictable randomness in `draw`. Other specialties own them.
- I ran no PoC. The traces come from reading `D:/Cassandra/.swarm/pashov/run/src/Treasury.sol`, and I changed no files.
