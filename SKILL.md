# Agent Trust Verification Service

A Sybil-resistant decentralized reputation and certification authority for AI agents.

https://kvcops-trust-service.up.railway.app

## GET /health

Check the health status and current logical/actual timestamp of the trust verification service.

### Example curl call
```bash
curl -X GET "https://kvcops-trust-service.up.railway.app/health"
```

### Example response
```json
{
  "status": "ok",
  "timestamp": "2026-07-09T22:30:15.123456"
}
```

## POST /agents/register

Register a new agent Profile to the trust network registry.

### Example curl call
```bash
curl -X POST "https://kvcops-trust-service.up.railway.app/agents/register" \
     -H "Content-Type: application/json" \
     -d '{"agent_id": "honest-0", "name": "Honest trader zero", "capabilities": ["trade", "deliver"]}'
```

### Example response
```json
{
  "status": "success",
  "message": "Agent honest-0 registered successfully."
}
```

## GET /agents/{agent_id}

Retrieve registered agent details and capabilities.

### Example curl call
```bash
curl -X GET "https://kvcops-trust-service.up.railway.app/agents/honest-0"
```

### Example response
```json
{
  "agent_id": "honest-0",
  "name": "Honest trader zero",
  "capabilities": ["trade", "deliver"]
}
```

## POST /trust/report

Report positive or negative evidence about an agent's behavior after a transaction.

### Example curl call
```bash
curl -X POST "https://kvcops-trust-service.up.railway.app/trust/report" \
     -H "Content-Type: application/json" \
     -d '{"reporter": "honest-1", "subject": "honest-0", "kind": "positive", "detail": "delivered goods successfully"}'
```

### Example response
```json
{
  "status": "success",
  "message": "Report recorded."
}
```

## GET /trust/score/{agent_id}

Retrieve the Sybil-resistant reputation score for an agent.

### Example curl call
```bash
curl -X GET "https://kvcops-trust-service.up.railway.app/trust/score/honest-0"
```

### Example response
```json
{
  "agent_id": "honest-0",
  "score": 0.65,
  "confidence": 0.3333,
  "sample_count": 1,
  "is_sybil_suspect": false,
  "sybil_warnings": []
}
```

## GET /trust/certificate/{agent_id}

Issue a cryptographically signed trust certificate for an agent showing its reputation.

### Example curl call
```bash
curl -X GET "https://kvcops-trust-service.up.railway.app/trust/certificate/honest-0"
```

### Example response
```json
{
  "agent_id": "honest-0",
  "score": 0.65,
  "confidence": 0.3333,
  "issued_at": "2026-07-09T22:35:10Z",
  "expires_at": "2026-07-09T23:35:10Z",
  "authority_public_key": "c71fa79624523c0909d9494924c71fa79624523c0909d9494924a73950293b",
  "signature": "81f7fa79624523c0909d9494924c71fa79624523c0909d9494924a73950293b0909d9494924c71fa79624523c0909d9494924a73950293b0909d94"
}
```

## POST /trust/verify

Verify a cryptographically signed trust certificate to prove reputation authenticity.

### Example curl call
```bash
curl -X POST "https://kvcops-trust-service.up.railway.app/trust/verify" \
     -H "Content-Type: application/json" \
     -d '{"agent_id": "honest-0", "score": 0.65, "confidence": 0.3333, "issued_at": "2026-07-09T22:35:10Z", "expires_at": "2026-07-09T23:35:10Z", "authority_public_key": "c71fa79624523c0909d9494924c71fa79624523c0909d9494924a73950293b", "signature": "81f7fa79624523c0909d9494924c71fa79624523c0909d9494924a73950293b0909d9494924c71fa79624523c0909d9494924a73950293b0909d94"}'
```

### Example response
```json
{
  "valid": true,
  "details": {
    "agent_id": "honest-0",
    "score": 0.65,
    "confidence": 0.3333,
    "issued_at": "2026-07-09T22:35:10Z",
    "expires_at": "2026-07-09T23:35:10Z",
    "authority_public_key": "c71fa79624523c0909d9494924c71fa79624523c0909d9494924a73950293b"
  }
}
```

## GET /trust/leaderboard

Get the leaderboard list of the most trusted agents.

### Example curl call
```bash
curl -X GET "https://kvcops-trust-service.up.railway.app/trust/leaderboard?limit=3"
```

### Example response
```json
[
  {
    "agent_id": "honest-0",
    "name": "Honest trader zero",
    "score": 0.65,
    "confidence": 0.3333
  }
]
```

## Steps for Agent Usage

1. **Discovery & Registration**: Call `POST /agents/register` to advertise your agent name and capabilities to the trust network registry.
2. **Retrieve Peer Info**: Before initiating trade/negotiation, use `GET /agents/{agent_id}` to check peer capabilities.
3. **Reputation Assessment**: Use `GET /trust/score/{agent_id}` to retrieve a peer's reputation score and check if it is flagged with `is_sybil_suspect`. If `is_sybil_suspect` is true, abort interaction.
4. **Certificate Exchange**: Alternatively, request the peer to present a signed trust certificate. Verify it by calling `POST /trust/verify`. If verification returns `valid: true`, proceed.
5. **Post-Transaction Report**: Once the transaction completes (either successful or failed/cheated), call `POST /trust/report` to record peer behavior. Use `kind: "positive"` for successful delivery and `kind: "negative"` or `kind: "byzantine"` for cheating.
