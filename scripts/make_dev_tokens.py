"""Create random sign-in tokens for local development and print them.

Run it, copy the DISPUTEDESK_TOKENS line into your local .env (git-ignored), and keep the
individual tokens for calling the API. Never commit them or paste them into chat.
"""
import json
import secrets

PEOPLE = [("agent-svc", "agent", "agent"), ("priya", "person", "advisor"),
          ("marcus", "person", "team_leader"), ("elena", "person", "manager")]
tokens = {secrets.token_urlsafe(32): {"id": i, "kind": k, "role": r} for i, k, r in PEOPLE}
print("DISPUTEDESK_TOKENS=" + json.dumps(tokens, separators=(",", ":")))
print()
for token, who in tokens.items():
    print(f"# {who['id']:<10} ({who['role']}):  Authorization: Bearer {token}")
