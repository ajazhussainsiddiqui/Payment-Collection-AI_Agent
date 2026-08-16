# Payment Collection Agent

A conversational AI agent that handles end-to-end payment collection over chat. Built with LangGraph for state management and LLM(Mistral) for extracting structured data from messy, real-world user input.

## What it does

The agent walks users through a full payment flow:

1. Greets and asks for an account ID
2. Looks up the account via API
3. Verifies identity (strict name match + one secondary factor)
4. Shows outstanding balance
5. Collects payment amount (supports partial payments)
6. Collects card details and validates them client-side
7. Processes payment via API
8. Recaps the result and closes cleanly

It handles natural language inputs like "my name is Nithin Jain", "DOB is May 14, 90", or "just clear the full amount" without breaking.

## Setup

### 1. Clone and install dependencies

```bash
git clone <https://github.com/ajazhussainsiddiqui/Payment-Collection-AI_Agent>
cd payment-agent
pip install -r requirements.txt
```

### 2. Set environment variables

Create a `.env` file in the project root:

```env
MISTRAL_API_KEY=your_mistral_api_key_here
```

The `BASE_URL` defaults to the provided API endpoint. You can override it if needed:

```env
BASE_URL=https://your-custom-endpoint.com
```

### 3. Run the CLI

```bash
python src/cli.py   # from home directory 
```

Type your messages and hit enter. Type `exit` or `quit` to stop.

## Using the Agent programmatically

The evaluator expects this exact interface:

```python
from agent import Agent

agent = Agent()
agent.next("Hi")
# -> {"message": "Hello! Welcome to the payment portal..."}

agent.next("My account is ACC1001")
# -> {"message": "Got your account ID. Let me look that up."}
```

Each call to `next()` represents one turn. The agent maintains all state internally.

## Architecture (quick overview)

- **LangGraph state machine**: Steps are nodes `GREETING`, `AWAIT_ACCOUNT_ID`, `VERIFICATION`, `AWAIT_AMOUNT`, `AWAIT_CARD`, `PAYMENT_PROCESSING`, etc.
- **LLM extractor**: A structured-output Mistral call pulls fields (account ID, name, DOB, card details) from free-form text. The prompt is step-aware but not restrictive, it still catches out-of-order info.
- **Deterministic validation**: Verification logic, card checks (Luhn, expiry, CVV), and amount bounds are all hardcoded. The LLM extracts; the code decides.
- **Retry limits**: Account lookup (2 retries), verification (3 retries), payment (2 retries). Terminal failures route to a clean close with a support message.

## Sample Conversations

### Happy path, full payment

```
User: hi
Agent: Hello! Welcome to the payment portal. Please provide your account ID (e.g., ACC1001).

User: yeah my account number is ACC1001 I think
Agent: Got your account ID. Let me look that up.

User: Nithin Jain
Agent: Please provide your date of birth (YYYY-MM-DD), last 4 digits of Aadhaar, or pincode.

User: DOB is 1990-05-14
Agent: Verification successful. Let's proceed.

Agent: Your outstanding balance is INR 1250.75. How much would you like to pay?

User: just clear the full amount
Agent: (proceeds to card collection)

User: card number is 4532015112830366, expires 12/2027, cvv 123, name Nithin Jain
Agent: Payment successful! Transaction ID: txn_1762510325322_l1fl4oy. Thank you for your payment.

Agent: Payment of INR 1250.75 was successful. Transaction ID: txn_1762510325322_l1fl4oy. Thank you for using our service. Goodbye!
```

### Verification failure, retries exhausted

```
User: ACC1001
Agent: Got your account ID. Let me look that up.

User: Rahul Mehta
Agent: Please provide your date of birth (YYYY-MM-DD), last 4 digits of Aadhaar, or pincode.

User: 1990-01-01
Agent: Verification failed. Please try again with correct details. (Attempt 1/3)

User: 1990-02-02
Agent: Verification failed. Please try again with correct details. (Attempt 2/3)

User: 1990-03-03
Agent: Maximum verification attempts exceeded. Please contact support.
```

### Payment failure, invalid card

```
User: ACC1001
... (verification passes) ...

User: 500
Agent: (asks for card)

User: card 1234567890123456, expiry 12/2027, cvv 123, name Nithin Jain
Agent: Payment failed: Invalid card number. Please provide your card details again. (Attempt 1/2)

User: 4532015112830366, 12/2027, 123, Nithin Jain
Agent: Payment successful! ...
```

### Edge case, leap year DOB (ACC1004)

```
User: ACC1004
Agent: Got your account ID. Let me look that up.

User: Rahul Mehta
Agent: Please provide your date of birth (YYYY-MM-DD), last 4 digits of Aadhaar, or pincode.

User: 1988-02-29
Agent: Verification successful. Let's proceed.
```

Note: `1988-02-29` is a valid leap-year date. The agent normalizes DOB inputs via `dateutil` and stores them in `YYYY-MM-DD` format for strict comparison.

## Evaluation

I tested the agent against a few scenarios:

| Test | What I checked | Result |
|------|---------------|--------|
| Happy path | Full flow from greet to payment | Pass |
| Verification fail x3 | Wrong DOB 3 times → terminal | Pass |
| Invalid card | Luhn fail → retry → success | Pass |
| Out-of-order input | User gives name before account ID | Pass |
| Zero balance (ACC1003) | Skips payment, closes immediately | Pass |
| 2-digit expiry year | "12/27" normalized to 2027 | Pass |
| Full amount keyword | "clear the full amount" resolves to balance | Pass |

Metrics I tracked manually:
- **Tool call correctness**: Payloads validated before API calls, no malformed requests
- **State consistency**: No re-asking for already-collected fields
- **Failure recovery**: All retryable errors give actionable guidance; terminal errors close cleanly

The agent struggles most when the LLM extractor misses a field buried in a very long, noisy sentence. In production I'd add a fallback regex extractor for high-confidence patterns (account IDs, card numbers) to reduce reliance on the LLM for simple extractions.

## Things I'd improve with more time

1. **Regex fallback extractor**: For account IDs and card numbers, regex is faster and more reliable than an LLM call.
2. **Persistent state**: Right now state lives in memory. For production, Redis or a DB.
3. **Better amount parsing**: "a thousand rupees" → 1000. Currently the LLM handles this okay but it's not guaranteed.
4. **Rate limiting**: Add backoff and circuit breaker for the payment API.
5. **Logging hygiene**: Card numbers are masked in logs, but I'd audit the full pipeline to make sure nothing leaks.
6. **TTs Model Integration**: This would be really fun to integrate TTs in this and make only chat agent to voice payment handling agent (by deffinetilly reaquired better architecture then this).
7. **Architecture Touchup**: If I get time, I would like to approach this problem bit differentilly (I know it doesn't sound like just improvement).
