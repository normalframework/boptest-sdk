import copy
import unittest

from project_model.graph import GraphError, graph_hash, validate_graph


def example():
    return {
        'schema': 'nf-project-graph/1', 'project_id': 'job-a', 'revision': '1',
        'nodes': [{'id': 'ahu', 'kind': 'equipment'}, {'id': 'temp', 'kind': 'point'},
                  {'id': 'seq', 'kind': 'controller'}, {'id': 'return', 'kind': 'equipment'}],
        'edges': [{'subject': 'ahu', 'predicate': 'hasPoint', 'object': 'temp'},
                  {'subject': 'seq', 'predicate': 'controls', 'object': 'ahu'},
                  {'subject': 'ahu', 'predicate': 'feeds', 'object': 'return'},
                  {'subject': 'return', 'predicate': 'feeds', 'object': 'ahu'}],
        'bindings': [{'point_id': 'temp', 'equipment_id': 'ahu', 'role': 'supply_air_temperature',
                      'unit': 'K', 'port': 'TSup_y', 'source_kind': 'model', 'commandable': False}],
        'parameters': [{'id': 'floor_area', 'unit': 'm2', 'value': None,
                        'provenance': {'status': 'unknown', 'source': 'records not supplied'}}],
    }


class ProjectGraphTests(unittest.TestCase):
    def test_flow_cycles_are_not_containment_cycles(self):
        graph = example()
        self.assertEqual(validate_graph(graph), graph)
        graph['edges'].extend([{'subject': 'ahu', 'predicate': 'hasPart', 'object': 'return'},
                               {'subject': 'return', 'predicate': 'hasPart', 'object': 'ahu'}])
        with self.assertRaisesRegex(GraphError, 'containment cycle'):
            validate_graph(graph)

    def test_hash_changes_with_revision_and_binding(self):
        graph = example()
        before = graph_hash(graph)
        reordered = dict(reversed(list(graph.items())))
        self.assertEqual(before, graph_hash(reordered))
        graph['bindings'][0]['port'] = 'TZone_y'
        self.assertNotEqual(before, graph_hash(graph))

    def test_return_value_is_detached(self):
        graph = example()
        result = validate_graph(graph)
        result['bindings'][0]['port'] = 'changed'
        self.assertEqual(graph['bindings'][0]['port'], 'TSup_y')

    def test_unknown_not_zero(self):
        graph = example()
        graph['parameters'][0]['value'] = 0
        with self.assertRaisesRegex(GraphError, 'unknown parameter'):
            validate_graph(graph)

    def test_binding_cannot_target_another_equipment(self):
        graph = example()
        graph['bindings'][0]['equipment_id'] = 'return'
        with self.assertRaisesRegex(GraphError, 'hasPoint'):
            validate_graph(graph)

    def test_reject_duplicate_ports_and_controller_ownership(self):
        graph = example()
        graph['bindings'].append(copy.deepcopy(graph['bindings'][0]))
        with self.assertRaisesRegex(GraphError, 'duplicate point'):
            validate_graph(graph)
        graph = example()
        graph['nodes'].append({'id': 'other', 'kind': 'controller'})
        graph['edges'].append({'subject': 'other', 'predicate': 'controls', 'object': 'ahu'})
        with self.assertRaisesRegex(GraphError, 'ownership'):
            validate_graph(graph)

    def test_command_bounds_reject_nan_and_booleans(self):
        for invalid in (float('nan'), float('inf'), True, None):
            graph = example()
            graph['bindings'][0].update(commandable=True, min=invalid, max=1)
            with self.assertRaisesRegex(GraphError, 'finite ordered'):
                validate_graph(graph)


if __name__ == '__main__':
    unittest.main()
