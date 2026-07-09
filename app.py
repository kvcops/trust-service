# SPDX-License-Identifier: Apache-2.0
"""Agent Trust Verification Service.

FastAPI web service that provides Sybil-resistant reputation, reporting,
and trust certification for autonomous AI agents.
"""

from __future__ import annotations

from collections import defaultdict
import datetime
import json
import math
from typing import Any, Dict, List, Literal, Set
from fastapi import FastAPI, HTTPException, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from cryptography.hazmat.primitives.asymmetric import ed25519

from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Agent Trust Verification Service",
    description="A Sybil-resistant decentralized reputation and certification authority for AI agents.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Cryptographic Keys (Ed25519)
# ---------------------------------------------------------------------------
# Generate a persistent deterministic private key from a seed for the service
seed = b"nandahack-agent-trust-verification-seed"
# Derive private key deterministically
# We hash the seed to get exactly 32 bytes for Ed25519
import hashlib
private_key_bytes = hashlib.sha256(seed).digest()
private_key = ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)
public_key = private_key.public_key()
public_key_hex = public_key.public_bytes_raw().hex()

# ---------------------------------------------------------------------------
# In-Memory DB (Simulating persistent state)
# ---------------------------------------------------------------------------
agents_db: Dict[str, Dict[str, Any]] = {}
# reporter -> subject -> list of raw report scores
raw_reports: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
# reporter -> subject -> positive count
positive_reports: Dict[str, Set[str]] = defaultdict(set)
# reporter -> subject -> negative count
negative_reports: Dict[str, Set[str]] = defaultdict(set)
# subject -> set of distinct reporters
distinct_reporters: Dict[str, Set[str]] = defaultdict(set)

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class AgentRegistration(BaseModel):
    agent_id: str = Field(..., description="Unique ID of the agent")
    name: str = Field(..., description="Human/Agent readable name")
    capabilities: List[str] = Field(default_factory=list, description="List of advertised agent skills")

class TrustReport(BaseModel):
    reporter: str = Field(..., description="Agent ID of the reporting agent")
    subject: str = Field(..., description="Agent ID of the subject being rated")
    kind: Literal["positive", "negative", "byzantine"] = Field(..., description="Nature of the report")
    detail: str = Field("", description="Optional details or message trail hash")

class ReputationScoreResponse(BaseModel):
    agent_id: str
    score: float
    confidence: float
    sample_count: int
    is_sybil_suspect: bool
    sybil_warnings: List[str]

class TrustCertificate(BaseModel):
    agent_id: str
    score: float
    confidence: float
    issued_at: str
    expires_at: str
    authority_public_key: str
    signature: str

# ---------------------------------------------------------------------------
# Sybil-Resistant Trust Core (2-pass Eigen-weighted algorithm)
# ---------------------------------------------------------------------------
def calculate_reputation(target_agent: str) -> Dict[str, Any]:
    """Calculate reputation using the 2-pass Sybil-resistant algorithm."""
    # Gather reports count per reporter-subject
    reporter_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    opinions: Dict[str, Dict[str, float]] = defaultdict(dict)
    
    # Process reports chronologically
    # Flatten all reports and sort by timestamp/sequence
    all_reports: List[Dict[str, Any]] = []
    for subject, reports in raw_reports.items():
        for r in reports:
            all_reports.append(r)
    all_reports.sort(key=lambda x: x["timestamp"])

    # Compute opinions (Pass 1)
    for r in all_reports:
        rep = r["reporter"]
        sub = r["subject"]
        val = 1.0 if r["kind"] == "positive" else -1.0
        
        reporter_counts[rep][sub] += 1
        count = reporter_counts[rep][sub]

        # Burst rate damping (EMA step size alpha decays beyond threshold)
        if count <= 3:
            alpha = 0.3
        else:
            alpha = 0.3 * (0.5 ** (count - 3))

        current = opinions[sub].get(rep, 0.0)
        opinions[sub][rep] = alpha * val + (1.0 - alpha) * current

    # Pass 1 score (simple unweighted average mapped to [0,1] via tanh)
    scores_pass1: Dict[str, float] = {}
    for sub in opinions:
        ops = opinions[sub]
        if not ops:
            scores_pass1[sub] = 0.5
        else:
            avg_op = sum(ops.values()) / len(ops)
            scores_pass1[sub] = 0.5 + 0.5 * math.tanh(avg_op)

    # Detect Collusion Rings
    # Mutual boost ring: reporter and subject only report positively on each other
    ring_members: Set[str] = set()
    reporters = distinct_reporters.get(target_agent, set())
    for reporter in reporters:
        if target_agent in positive_reports[reporter] and reporter in positive_reports[target_agent]:
            if target_agent not in negative_reports[reporter] and reporter not in negative_reports[target_agent]:
                ring_members.add(reporter)

    # Pass 2 Weighted combination
    target_opinions = opinions.get(target_agent, {})
    if not target_opinions:
        return {
            "score": 0.5,
            "confidence": 0.0,
            "sample_count": 0,
            "is_sybil_suspect": False,
            "warnings": []
        }

    weighted_sum = 0.0
    total_weight = 0.0
    warnings: List[str] = []

    for reporter, op in target_opinions.items():
        rep_credibility = scores_pass1.get(reporter, 0.5)
        weight = max(0.1, rep_credibility)

        # Apply collusion ring penalty
        if reporter in ring_members:
            weight *= 0.1
            warnings.append(f"Collusion ring detected with reporter {reporter}")

        # Burst flood warning
        if reporter_counts[reporter][target_agent] > 5:
            warnings.append(f"Burst report pattern detected from reporter {reporter}")

        weighted_sum += op * weight
        total_weight += weight

    avg_opinion = weighted_sum / total_weight if total_weight > 0 else 0.0
    
    # Scale score based on distinct reporters to represent agreement volume
    distinct_count = len(reporters)
    scaled_opinion = avg_opinion * math.sqrt(distinct_count)
    final_score = 0.5 + 0.5 * math.tanh(scaled_opinion)
    confidence = min(1.0, distinct_count / 3.0)

    # Mark as Sybil suspect if warned or score degraded heavily by penalties
    is_sybil = len(warnings) > 0 or (final_score < 0.3 and distinct_count > 10)

    return {
        "score": round(final_score, 4),
        "confidence": round(confidence, 4),
        "sample_count": sum(reporter_counts[rep][target_agent] for rep in reporters),
        "is_sybil_suspect": is_sybil,
        "warnings": warnings
    }

# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------
@app.get("/health")
def health_check():
    """Simple service health check."""
    return {"status": "ok", "timestamp": datetime.datetime.utcnow().isoformat()}

@app.get("/skill.md", response_class=PlainTextResponse)
def get_skill():
    """Serves the raw SKILL.md file for the NANDA Town stock agent."""
    try:
        with open("SKILL.md", "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="SKILL.md file not found on the server.")

@app.post("/agents/register", status_code=status.HTTP_201_CREATED)
def register_agent(reg: AgentRegistration):
    """Register a new agent Profile."""
    agents_db[reg.agent_id] = reg.model_dump()
    return {"status": "success", "message": f"Agent {reg.agent_id} registered successfully."}

@app.get("/agents/{agent_id}")
def get_agent(agent_id: str):
    """Retrieve details of a registered agent."""
    if agent_id not in agents_db:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found.")
    return agents_db[agent_id]

@app.post("/trust/report")
def report_trust(report: TrustReport):
    """Report positive or negative evidence about an agent's behavior."""
    if report.subject not in agents_db:
        # Auto register subject to keep simulator runs smooth
        agents_db[report.subject] = {"agent_id": report.subject, "name": f"AutoRegister-{report.subject}", "capabilities": []}
    if report.reporter not in agents_db:
        agents_db[report.reporter] = {"agent_id": report.reporter, "name": f"AutoRegister-{report.reporter}", "capabilities": []}

    # Record report
    report_dict = report.model_dump()
    report_dict["timestamp"] = datetime.datetime.utcnow().timestamp()
    raw_reports[report.subject].append(report_dict)
    distinct_reporters[report.subject].add(report.reporter)

    if report.kind == "positive":
        positive_reports[report.reporter].add(report.subject)
    else:
        negative_reports[report.reporter].add(report.subject)

    return {"status": "success", "message": "Report recorded."}

@app.get("/trust/score/{agent_id}", response_model=ReputationScoreResponse)
def get_reputation(agent_id: str):
    """Compute the Sybil-resistant reputation score of an agent."""
    if agent_id not in agents_db:
        # Default neutral for unregistered
        return ReputationScoreResponse(
            agent_id=agent_id,
            score=0.5,
            confidence=0.0,
            sample_count=0,
            is_sybil_suspect=False,
            sybil_warnings=[]
        )
    
    rep = calculate_reputation(agent_id)
    return ReputationScoreResponse(
        agent_id=agent_id,
        score=rep["score"],
        confidence=rep["confidence"],
        sample_count=rep["sample_count"],
        is_sybil_suspect=rep["is_sybil_suspect"],
        sybil_warnings=rep["warnings"]
    )

@app.get("/trust/certificate/{agent_id}", response_model=TrustCertificate)
def get_trust_certificate(agent_id: str):
    """Issue a cryptographically signed trust certificate for an agent."""
    if agent_id not in agents_db:
        raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found.")

    rep = calculate_reputation(agent_id)
    
    # Define issue and expiry times
    now = datetime.datetime.utcnow()
    issued_at = now.isoformat() + "Z"
    expires_at = (now + datetime.timedelta(hours=1)).isoformat() + "Z"

    # Construct document to sign
    cert_data = {
        "agent_id": agent_id,
        "score": rep["score"],
        "confidence": rep["confidence"],
        "issued_at": issued_at,
        "expires_at": expires_at,
        "authority_public_key": public_key_hex
    }
    
    # Deterministic JSON signing
    serialized_cert = json.dumps(cert_data, sort_keys=True).encode()
    signature_bytes = private_key.sign(serialized_cert)
    signature_hex = signature_bytes.hex()

    return TrustCertificate(
        agent_id=agent_id,
        score=rep["score"],
        confidence=rep["confidence"],
        issued_at=issued_at,
        expires_at=expires_at,
        authority_public_key=public_key_hex,
        signature=signature_hex
    )

@app.post("/trust/verify")
def verify_trust_certificate(cert: TrustCertificate):
    """Verify a cryptographically signed trust certificate issued by this authority."""
    # Reconstruct data dictionary to verify
    cert_data = {
        "agent_id": cert.agent_id,
        "score": cert.score,
        "confidence": cert.confidence,
        "issued_at": cert.issued_at,
        "expires_at": cert.expires_at,
        "authority_public_key": cert.authority_public_key
    }
    
    if cert.authority_public_key != public_key_hex:
        return {"valid": False, "reason": "Certificate was not signed by this trust authority."}
        
    # Verify expiration
    try:
        expiry_dt = datetime.datetime.fromisoformat(cert.expires_at.replace("Z", ""))
        if datetime.datetime.utcnow() > expiry_dt:
            return {"valid": False, "reason": "Certificate has expired."}
    except Exception:
        return {"valid": False, "reason": "Invalid expiration timestamp format."}

    serialized_cert = json.dumps(cert_data, sort_keys=True).encode()
    signature_bytes = bytes.fromhex(cert.signature)

    try:
        public_key.verify(signature_bytes, serialized_cert)
        return {"valid": True, "details": cert_data}
    except Exception:
        return {"valid": False, "reason": "Invalid signature. Certificate has been tampered with."}

@app.get("/trust/leaderboard")
def get_leaderboard(limit: int = 10):
    """Retrieve top-trusted agents."""
    leaderboard = []
    for agent_id in agents_db:
        rep = calculate_reputation(agent_id)
        # Only include agents with confidence > 0
        if rep["confidence"] > 0:
            leaderboard.append({
                "agent_id": agent_id,
                "name": agents_db[agent_id]["name"],
                "score": rep["score"],
                "confidence": rep["confidence"]
            })
    
    # Sort by score desc, then confidence desc
    leaderboard.sort(key=lambda x: (-x["score"], -x["confidence"]))
    return leaderboard[:limit]
