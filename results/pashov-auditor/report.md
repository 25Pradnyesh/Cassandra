# 🔐 Security Review — run

---

## Scope

|  |  |
| --- | --- |
| **Mode** | filename |
| **Files reviewed** | `src/Treasury.sol` |
| **Confidence threshold (1-100)** | 75 |

---

## Findings

[100] **1. The withdraw function sends ETH before it clears the balance**

`Treasury.withdraw` · Confidence: 100

**Description**
An attacker calls `withdraw` or `withdrawSafely` again before the balance changes, so the attacker takes the ETH of other users.

**Fix**

```diff
         uint256 amount = balances[msg.sender];
+        balances[msg.sender] = 0;
         (bool ok,) = msg.sender.call{value: amount}("");
         require(ok, "send failed");
-        balances[msg.sender] = 0;
```

---

[75] **2. The draw pays one ticket price and locks the other tickets**

`Treasury.draw` · Confidence: 75

**Description**
`draw` pays only 0.1 ether and deletes all entries, so the other ticket ETH stays in the contract with no function that sends it.

**Fix (Option A — pay the full pot)**:

```diff
+        uint256 prize = players.length * 0.1 ether;
         delete players;
-        payable(winner).transfer(0.1 ether);
+        payable(winner).transfer(prize);
```

**Fix (Option B — record the pot)**:

Record the pot of the current round in `enter`, pay the full pot in `draw`, then reset the pot.

---

[75] **3. A large player list makes every draw fail**

`Treasury.draw` · Confidence: 75

**Description**
`enter` sets no limit and `delete players` clears every entry in one call, so enough entries exceed the gas limit forever.

**Fix (Option A — limit the entries)**:

```diff
     function enter() external payable {
         require(msg.value == 0.1 ether, "ticket is 0.1");
+        require(players.length < MAX_PLAYERS, "round full");
         players.push(msg.sender);
```

`MAX_PLAYERS` is a new constant. Choose a value that keeps `draw` below the gas limit.

**Fix (Option B — new round key)**:

Start a new round with a new mapping key instead of `delete players`.

---

[75] **4. The draw picks the winner from block values that others can influence**

`Treasury.draw` · Confidence: 75

**Description**
A block builder or the owner reads the block values, then chooses the block or adds entries, and thus influences who wins.

**Fix (Option A — verifiable randomness)**:

Use a verifiable random function, and close entries before the contract requests the random number.

**Fix (Option B — commit-reveal)**:

Use a verifiable random function or a commit-reveal scheme for the winner index.

---

Findings List

| # | Confidence | Title |
|---|---|---|
| 1 | [100] | The withdraw function sends ETH before it clears the balance |
| 2 | [75] | The draw pays one ticket price and locks the other tickets |
| 3 | [75] | A large player list makes every draw fail |
| 4 | [75] | The draw picks the winner from block values that others can influence |

---

## Leads

_Vulnerability trails with concrete code smells where the full exploit path could not be completed in one analysis pass. These are not false positives — they are high-signal leads for manual review. Not scored._

- **A winner contract that rejects ETH makes the draw fail** — `Treasury.draw` — Code smells: `transfer` with 2300 gas, a push payment, no function removes an entry — A contract player that needs more gas never gets the prize; a later block can select another player, so we did not prove a permanent block.
- **Any caller can change the fee value** — `Treasury.setFee` — Code smells: no `onlyOwner`, no upper limit on `newFee` — Any caller can set `feeBps` to any value, but no code in this contract reads it, so we found no loss.

---

> ⚠️ This review was performed by an AI assistant. AI analysis can never verify the complete absence of vulnerabilities and no guarantee of security is given. Team security reviews, bug bounty programs, and on-chain monitoring are strongly recommended. For a consultation regarding your projects' security, visit [https://www.pashov.com](https://www.pashov.com)
