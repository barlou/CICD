import tempfile
import unittest
from pathlib import Path

from tools.aws.config import ConfigError, load_config


class ConfigTests(unittest.TestCase):
    def _load(self, content: str):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "cicd.config.yml"
        path.write_text(content, encoding="utf-8")
        return load_config(path)

    def test_rejects_embedded_aws_credentials(self):
        content = '''
module: demo
infrastructure:
  enabled: true
  aws:
    account_id: "123456789012"
    region: eu-west-3
  resources: {}
aws_secret_access_key: forbidden
'''
        with self.assertRaises(ConfigError):
            self._load(content)

    def test_loads_minimal_valid_infrastructure_config(self):
        result = self._load('''
module: demo
infrastructure:
  enabled: true
  aws:
    account_id: "123456789012"
    region: eu-west-3
  tags: {}
  resources: {}
''')
        self.assertTrue(result["enabled"])
        self.assertEqual(result["aws"]["account_id"], "123456789012")
        self.assertEqual(result["resources"], {})
        self.assertEqual(result["project"], "demo")

    def test_missing_infrastructure_disables_aws(self):
        result = self._load('''
module: demo
paths:
  src: src
''')
        self.assertFalse(result["enabled"])
        self.assertEqual(result["resources"], {})

    def test_disabled_infrastructure_does_not_require_aws(self):
        result = self._load('''
module: demo
infrastructure:
  enabled: false
''')
        self.assertFalse(result["enabled"])


if __name__ == "__main__":
    unittest.main()
