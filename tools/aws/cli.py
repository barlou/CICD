from __future__ import annotations 
import argparse, json, sys, os
from pathlib import Path

from .config import ConfigError, load_config
from .engine import InfrastructureEngine

def main() -> int:
    parser = argparse.ArgumentParser(description="Generic declarative AWS infrastructure check/apply using the consumer cicd.config.yml")
    parser.add_argument("--config", required=True, help="Path to consumer cicd.config.yml")
    parser.add_argument("--mode", choice=("check", "apply"), required=True)
    parser.add_argument("--expected-project", required=True)
    parser.add_argument("--expected-environment", required=True)
    parser.add_argument("--report", default="aws-infrastructure-report.json")
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        config["project"] = args.expected_project
        config["environment"] = args.expected_environment 
        
        if not config.get("enabled", True):
            from .reporter import Reporter
            reporter = Reporter()
            reporter.add("infrastructure", "skipped", "AWS infrastructure management is disabled or not configured; no AWS calls ware made")
        else:
            reporter = InfrastructureEngine(config, args.mode).run()
        reporter.write(args.report, config["project"], config["environment"], args.mode)
        document = reporter.document(config["project"], config["environment"], args.mode)
        print(json.dumps(document, indent=2))

        github_output = os.get_env("GITHUB_OUTPUT")
        if github_output:
            with open(github_output, "a", encoding="utf-8") as output:
                output.write(f"result={reporter.summary}\n")
        return 1 if reporter.summary == "failure" else 0
    except (ConfigError, RuntimeError, ValueError) as e:
        print(f"::error::{e}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())