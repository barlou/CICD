import unittest

from tools.aws.dependencies import DependencyError, DependencyGraph


class DependencyGraphTests(unittest.TestCase):
    def test_infers_ec2_network_and_ebs_dependencies(self):
        resources = {
            "ebs": [{"name": "data", "volume_id": "vol-abc", "instance_id": "i-abc"}],
            "ec2": [{"name": "app", "instance_id": "i-abc", "subnet_id": "subnet-abc"}],
            "networking": [{"name": "network", "vpc_id": "vpc-abc", "subnet_ids": ["subnet-abc"]}],
        }
        graph = DependencyGraph(resources)
        self.assertEqual(
            [node.key for node in graph.ordered()],
            ["networking.network", "ec2.app", "ebs.data"],
        )

    def test_explicit_dependencies_accept_qualified_or_unique_name(self):
        graph = DependencyGraph({
            "s3": [{"name": "artifacts"}],
            "rds": [{"name": "database", "depends_on": ["s3.artifacts"]}],
        })
        self.assertEqual([node.key for node in graph.ordered()], ["s3.artifacts", "rds.database"])

    def test_rejects_unknown_explicit_dependency(self):
        with self.assertRaisesRegex(DependencyError, "unknown resource"):
            DependencyGraph({"ec2": [{"name": "app", "depends_on": ["networking.vpc"]}]})

    def test_rejects_dependency_cycle(self):
        with self.assertRaisesRegex(DependencyError, "cycle"):
            DependencyGraph({
                "ec2": [{"name": "app", "depends_on": ["s3.artifacts"]}],
                "s3": [{"name": "artifacts", "depends_on": ["ec2.app"]}],
            })

    def test_rejects_duplicate_resource_names_within_type(self):
        with self.assertRaisesRegex(DependencyError, "Duplicate"):
            DependencyGraph({"s3": [{"name": "same"}, {"name": "same"}]})

    def test_rejects_ambiguous_unqualified_dependency(self):
        with self.assertRaisesRegex(DependencyError, "ambiguous"):
            DependencyGraph({
                "s3": [{"name": "shared"}],
                "rds": [{"name": "shared"}],
                "ec2": [{"name": "app", "depends_on": ["shared"]}],
            })

    def test_reverse_order_is_dependency_safe_for_future_deletes(self):
        graph = DependencyGraph({
            "networking": [{"name": "vpc", "vpc_id": "vpc-abc"}],
            "ec2": [{"name": "app", "instance_id": "i-abc", "vpc_id": "vpc-abc"}],
        })
        self.assertEqual([n.key for n in graph.reverse_order()], ["ec2.app", "networking.vpc"])


if __name__ == "__main__":
    unittest.main()
