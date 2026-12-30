import tempfile
import unittest
from pathlib import Path

from tools.aws.config import ConfigError, load_config


class ConfigTests(unittest.TestCase):
    def test_rejects_embedded_aws_credentials(self):
        content = '''apiVersion: cicd.aws/v1
project: demo
environment: dev
aws:
  account_id: "123456789012"
  region: eu-west-3
tags: {}
resources: {}
aws_secret_access_key: forbidden
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "aws.yml"
            path.write_text(content)
            with self.assertRaises(ConfigError):
                load_config(path)

    def test_loads_minimal_valid_config(self):
        content = '''apiVersion: cicd.aws/v1
project: demo
environment: dev
aws:
  account_id: "123456789012"
  region: eu-west-3
tags: {}
resources: {}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "aws.yml"
            path.write_text(content)
            result = load_config(path)
            self.assertEqual(result["project"], "demo")


if __name__ == "__main__":
    unittest.main()
