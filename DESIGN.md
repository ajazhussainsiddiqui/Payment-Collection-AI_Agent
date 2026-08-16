# Design Document: Payment Collection Agent

## 1. Architecture Overview

The agent is built around a **LangGraph state machine** with a clear separation between *extraction* (what the user said) and *validation* (whether it's correct). Here's how a single turn flows:

```
User Input
    |
    v
extract_fields_node  --->  LLM (Mistral) pulls structured data from free-form text
    |
    v
route_step  --->  Reads current_step, routes to the right handler
    |
    v
<step-specific node>  --->  Validates inputs, calls APIs, updates state
    |
    v
__end__  --->  Returns the last AI message to the caller
```

### State shape

The `AgentState` TypedDict holds everything: conversation history, extracted fields (account_id, full_name, dob, card_number, etc.), retry counters, and the current phase. Between turns, the `Agent` class persists this state in memory. Each `next()` call appends the user's message, runs the graph, and returns the latest AI response.

### Key nodes

| Node | Responsibility |
|------|---------------|
| `extract_fields_node` | Runs the LLM extractor with a step-aware prompt. Normalizes DOB and masks card numbers before logging. |
| `greeting_node` / `await_account_id_node` | Handles the open and the account ID collection. |
| `account_lookup_node` | Calls `/api/lookup-account`, handles 404 vs. 5xx, enforces retry limit. |
| `verification_node` | Strict comparison: exact name match + one secondary factor (DOB, Aadhaar last 4, or pincode). Counts attempts, caps at 3. |
| `balance_node` | Shows balance. If zero, skips straight to completion. |
| `await_amount_node` | Validates amount > 0, ≤ 2 decimal places, ≤ balance. Interprets "full amount" keywords. |
| `await_card_node` | Checks all card fields present, then runs client-side validation (Luhn, CVV length, expiry). |
| `payment_node` | Calls `/api/process-payment`, maps API error codes to user-friendly retry/terminal messages. |
| `completion_node` | Recaps transaction (if any), clears all PII from state, says goodbye. |
| `terminal_failure_node` | Clean close with a support message. Preserves specific error text when available. |

---

## 2. Key Decisions

### LLM extracts, code decides

I use Mistral with structured output (`with_structured_output`) to pull fields from messy user text, but I do not let the LLM make business decisions. Verification, card validation, and amount checks are all hardcoded. Why? Because LLMs hallucinate boundaries. A model might decide "Nithin Jain" and "Nitin Jain" are "close enough", the requirements say strict matching, so the code enforces `==`.

### Step-aware but not step-restrictive extraction

The extractor prompt includes the current step as context, but I explicitly tell the LLM: *"if the user provides other relevant information that belongs to a different step, extract it as well."* This lets someone say "Hi I'm Nithin Jain, my account is ACC1001" in one message without losing the name. The tradeoff is slightly more noise in the extracted fields, but the state machine only reads what it needs at each step.

### Client-side card validation before API call

The API already validates cards, but I validate Luhn, CVV, and expiry locally first. This saves an API round-trip for obvious garbage input and gives the user faster feedback. I clear card fields on failure so the user re-enters everything, slightly annoying, but safer than keeping a potentially wrong CVV around.

### Retry limits with terminal failure

- Account lookup: 2 retries (including the first attempt)
- Verification: 3 retries
- Payment: 2 retries

After exhaustion, the agent routes to `TERMINAL_FAILURE` and closes cleanly. I chose not to loop forever because real users get frustrated, and the API isn't going to change its mind.

### State cleanup on completion

The `completion_node` wipes `account_data`, card numbers, DOB, Aadhaar, and pincode from state. The API doesn't persist balance changes anyway, but this ensures no sensitive data hangs around in memory if the agent instance is reused or inspected.

---

## 3. Tradeoffs

| Decision | Upside | Downside |
|----------|--------|----------|
| Single LLM call per turn for extraction | Simple, one round-trip | If the LLM misses a field in a very long message, the user gets re-asked |
| Hardcoded verification logic | Strict, deterministic, auditable | No tolerance for typos in names — "Nithin" vs "Nitin" fails |
| Clearing all card fields on retry | Prevents partial/corrupted card state | User must re-type everything, not just the wrong field |
| In-memory state only | Fast, no infra dependency | State lost if process restarts; no horizontal scaling |
| No regex fallback for extraction | Cleaner codebase, one extraction path | Higher latency and cost per turn compared to regex |
| Mistral Large for extraction | Good at parsing messy Indian names and dates | Requires an API key; not self-hostable |

The biggest tradeoff is the **strict verification**. The spec demands exact name matching, so I implemented it literally. In a real product, I'd push back on this, exact name matching breaks on legitimate variations (middle name inclusion, spacing differences) and creates a poor user experience. But for this assignment, the code does what the requirements say.

---

## 4. What I'd Improve With More Time  
Well I do talk about this in [README.md](README.md) file. Well is a summary thought: In implemented one, due to tradeoff between security and humnoid interaction. I choose security, But I am not really much happy about this. Next time I will try to make more humanoid agent without security compermising. it will consume of time.  