"""The Billing Dispute Agent (Step 3): a LangGraph flow around the DisputeDesk connector.

Principles enforced in code, not in prompts: the model reads and judges but never produces a
money figure, a tier, a queue decision or customer wording; it can only add caution.
"""
