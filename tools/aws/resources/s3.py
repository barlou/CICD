from __future__ import annotations
from .base import ResourceAdapter


class S3Adapter(ResourceAdapter):
    name = "s3"
    def run(self, config: dict, reporter) -> None:
        bucket = config.get("bucket")
        if not bucket or not bucket.get("name"):
            reporter.add(self.name, "error", "s3.bucket.name is required")
            return
        name = bucket["name"]
        client = self.session.client("s3", region_name=self.region)
        try:
            client.head_bucket(Bucket=name)
            exists = True
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if code in {"404", "NoSuchBucket", "NotFound"}:
                exists = False
            else:
                reporter.add(self.name, "error", f"Cannot inspect bucket {name}: {exc}")
                return
        if not exists:
            if self.mode != "apply" or not bucket.get("create_if_missing", False):
                reporter.add(self.name, "drift", f"Bucket {name} is missing; creation not applied")
                return
            try:
                args = {"Bucket": name}
                if self.region != "us-east-1":
                    args["CreateBucketConfiguration"] = {"LocationConstraint": self.region}
                client.create_bucket(**args)
                reporter.add(self.name, "changed", f"Created bucket {name}")
            except Exception as exc:
                reporter.add(self.name, "error", f"Bucket creation failed: {exc}")
                return
        try:
            if bucket.get("versioning") is True:
                status = client.get_bucket_versioning(Bucket=name).get("Status")
                if status != "Enabled":
                    if self.mode == "apply":
                        client.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
                        reporter.add(self.name, "changed", f"Enabled versioning on {name}")
                    else:
                        reporter.add(self.name, "drift", f"Versioning is not enabled on {name}")
            encryption = bucket.get("encryption", {})
            if encryption.get("enabled", True):
                desired = encryption.get("type", "AES256")
                try:
                    actual_cfg = client.get_bucket_encryption(Bucket=name).get("ServerSideEncryptionConfiguration", {}).get("Rules", [])
                except Exception as encryption_exc:
                    code = getattr(encryption_exc, "response", {}).get("Error", {}).get("Code", "")
                    if code in {"ServerSideEncryptionConfigurationNotFoundError", "NoSuchServerSideEncryptionConfiguration"}:
                        actual_cfg = []
                    else:
                        raise
                actual = actual_cfg[0].get("ApplyServerSideEncryptionByDefault", {}).get("SSEAlgorithm") if actual_cfg else None
                if actual != desired:
                    if self.mode == "apply":
                        rule = {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": desired}}
                        if desired == "aws:kms" and encryption.get("kms_key_id"):
                            rule["ApplyServerSideEncryptionByDefault"]["KMSMasterKeyID"] = encryption["kms_key_id"]
                        client.put_bucket_encryption(Bucket=name, ServerSideEncryptionConfiguration={"Rules": [rule]})
                        reporter.add(self.name, "changed", f"Configured {desired} encryption on {name}")
                    else:
                        reporter.add(self.name, "drift", f"Encryption differs on {name}", {"expected": desired, "actual": actual})
            if self.tags:
                existing = {tag["Key"]: tag["Value"] for tag in client.get_bucket_tagging(Bucket=name).get("TagSet", [])} if self._has_tags(client, name) else {}
                missing = {key: value for key, value in self.tags.items() if existing.get(key) != str(value)}
                if missing and self.mode == "apply":
                    merged = {**existing, **{k: str(v) for k, v in self.tags.items()}}
                    client.put_bucket_tagging(Bucket=name, Tagging={"TagSet": [{"Key": k, "Value": v} for k, v in merged.items()]})
                    reporter.add(self.name, "changed", f"Applied mandatory tags to {name}", {"tags": missing})
                elif missing:
                    reporter.add(self.name, "drift", f"Missing or incorrect mandatory tags on {name}", {"tags": missing})
            reporter.add(self.name, "ok", f"S3 bucket checked: {name}")
        except Exception as exc:
            reporter.add(self.name, "error", f"S3 configuration check failed for {name}: {exc}")

    @staticmethod
    def _has_tags(client, name: str) -> bool:
        try:
            client.get_bucket_tagging(Bucket=name)
            return True
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
            if code in {"NoSuchTagSet", "NoSuchTagSetError"}:
                return False
            raise
