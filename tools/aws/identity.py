from __future__ import annoations 
from typing import Any 

import boto3

def get_identity(session: boto3.Session | None = None) -> dict[str, Any]:
    sts = (session or boto3.Session()).client("sts")
    result = sts.get_caller_identity()
    return {"account": result.get("Account"), "arn": result.get("Arn"), "user_id": result.get("UserId")}

def validate_identity(expected_account: str, expected_role_arn: str | None = None,
                    session: boto3.Session | None = None) -> dict[str, Any]:
    identity = get_identity(session)
    actual_identity = str(identity.get("account") or "")
    if actual_identity != str(expected_account):
        raise RuntimeError(f"AWS account mismatch: expected {expected_account}, got {identity["account"]}")
    if expected_role_arn:
        # Github OIDC returns an STS assumed-role ARN, while configuration usually
        # contain the IAM role ARN. Compare account + role name, not ARN strings
        expected_name = expected_role_arn.rsplit("/", 1)[-1]
        actual_arn = str(identity.get("arn") or "")
        assume_role_prefix = f"arn:aws:sts::{expected_account}:assume-role/{expected_name}/"
        if actual_arn != expected_role_arn and not actual_arn.startswith(assume_role_prefix):
            raise RuntimeError(f"AWS role mismatch: expected role {expected_name}, got {actual_arn}")
        return identity