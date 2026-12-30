from __future__ import annotations 
import argparse, json, sys
from pathlib import Path

from .config import ConfigError, load_config
from .engine import InfrastructureEngine

def main() -> int:
    parser = argparse.ArgumentParser(description="Generic declarative AWS infrastructure check/apply")
    parser.add_argument("--config", required=True, help="Consumer project's AWS YAML configuration")
    parser.add_argument("--mode", choice=("check", "apply"), required=True)
    parser.add_argument("--expected-project")
    parser.add_argument("--expected-environment")
    parser.add_argument("--report", default="aws-infrastructure-report.json")
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        if args.expected_project and config["project"] != args.expected_project:
            raise RuntimeError(f"Project mismatch: workflow={args.expected_project}, config={config['project']}")
        if args.expected_environment and config["environment"] != args.expected_environment:
            raise RuntimeError(f"Environment mismatch: workflow={args.expected_environment}, config={config['environment']}")
        reporter = InfrastructureEngine(config, args.mode).run()
        reporter.write(args.report, config["project"], config["environment"], args.mode)
        document = reporter.document(config["project"], config["environment"], args.mode)
        print(json.dumps(document, indent=2))
        import os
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