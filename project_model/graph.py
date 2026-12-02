"""Validated project identity and topology; contains no field addresses or execution code."""
from __future__ import annotations

import hashlib
import json
import math


class GraphError(ValueError):
    pass


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise GraphError(f'{label} must be a nonempty string')
    return value


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_graph(graph):
    """Reject ambiguous command identity and containment; physical flow cycles are legal.

    Returns a detached JSON value so callers cannot mutate a registered graph by alias.
    Values, bindings and provenance remain explicit; this does not claim model sizing/fidelity.
    """
    if not isinstance(graph, dict) or graph.get('schema') != 'nf-project-graph/1':
        raise GraphError('expected nf-project-graph/1')
    for key in ('project_id', 'revision'):
        _text(graph.get(key), key)
    nodes = graph.get('nodes')
    edges = graph.get('edges')
    bindings = graph.get('bindings')
    if not isinstance(nodes, list) or not nodes:
        raise GraphError('nodes must be a nonempty list')
    if not isinstance(edges, list) or not isinstance(bindings, list):
        raise GraphError('edges and bindings must be lists')
    kinds = {}
    allowed_kinds = {'project', 'site', 'space', 'zone', 'equipment', 'point', 'controller', 'model'}
    for node in nodes:
        if not isinstance(node, dict):
            raise GraphError('node must be an object')
        identity = _text(node.get('id'), 'node id')
        if identity in kinds or node.get('kind') not in allowed_kinds:
            raise GraphError('duplicate node or unsupported node kind')
        kinds[identity] = node['kind']
    relationships = set()
    parents = {}
    controllers = {}
    for edge in edges:
        if not isinstance(edge, dict):
            raise GraphError('edge must be an object')
        subject, predicate, target = (edge.get(k) for k in ('subject', 'predicate', 'object'))
        for value in (subject, predicate, target):
            _text(value, 'edge identifier')
        if subject not in kinds or target not in kinds:
            raise GraphError('edge endpoint is unknown')
        if predicate not in {'hasPart', 'hasPoint', 'feeds', 'controls', 'serves'}:
            raise GraphError('unsupported relationship')
        triple = (subject, predicate, target)
        if triple in relationships or subject == target:
            raise GraphError('duplicate or self edge')
        relationships.add(triple)
        if predicate == 'hasPart':
            if target in parents:
                raise GraphError('containment has multiple parents')
            parents[target] = subject
        if predicate == 'hasPoint' and (kinds[subject] != 'equipment' or kinds[target] != 'point'):
            raise GraphError('hasPoint requires equipment and point')
        if predicate == 'controls':
            if kinds[subject] != 'controller' or kinds[target] != 'equipment' or target in controllers:
                raise GraphError('equipment requires unambiguous controller ownership')
            controllers[target] = subject
    for node in kinds:
        seen = set()
        cursor = node
        while cursor in parents:
            if cursor in seen:
                raise GraphError('containment cycle')
            seen.add(cursor)
            cursor = parents[cursor]
    point_ids, ports = set(), set()
    for binding in bindings:
        if not isinstance(binding, dict):
            raise GraphError('binding must be an object')
        point, equipment = binding.get('point_id'), binding.get('equipment_id')
        _text(point, 'binding point_id')
        _text(equipment, 'binding equipment_id')
        if kinds.get(point) != 'point' or kinds.get(equipment) != 'equipment':
            raise GraphError('binding identity/type mismatch')
        if (equipment, 'hasPoint', point) not in relationships:
            raise GraphError('binding lacks graph hasPoint relationship')
        for key in ('role', 'unit', 'port'):
            _text(binding.get(key), f'binding {key}')
        if point in point_ids or binding['port'] in ports:
            raise GraphError('duplicate point/port binding')
        point_ids.add(point)
        ports.add(binding['port'])
        if binding.get('source_kind') not in {'model', 'derived', 'input_echo', 'measured', 'design'}:
            raise GraphError('binding requires explicit source_kind')
        if type(binding.get('commandable')) is not bool:
            raise GraphError('binding commandable must be boolean')
        if binding['commandable']:
            low, high = binding.get('min'), binding.get('max')
            if not _finite(low) or not _finite(high) or low > high:
                raise GraphError('command requires finite ordered bounds')
    parameters = graph.get('parameters', [])
    if not isinstance(parameters, list):
        raise GraphError('parameters must be a list')
    parameter_ids = set()
    for parameter in parameters:
        if not isinstance(parameter, dict):
            raise GraphError('parameter must be an object')
        identity = _text(parameter.get('id'), 'parameter id')
        if identity in parameter_ids:
            raise GraphError('duplicate parameter id')
        parameter_ids.add(identity)
        _text(parameter.get('unit'), 'parameter unit')
        provenance = parameter.get('provenance')
        if not isinstance(provenance, dict) or provenance.get('status') not in {
            'documented', 'measured', 'derived', 'assumed', 'unknown'
        }:
            raise GraphError('parameter requires provenance status')
        _text(provenance.get('source'), 'parameter provenance source')
        if provenance['status'] == 'unknown':
            if parameter.get('value') is not None:
                raise GraphError('unknown parameter must have null value')
        elif 'value' not in parameter or parameter['value'] is None:
            raise GraphError('known parameter needs a value')
    try:
        return json.loads(json.dumps(graph, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise GraphError('graph must be finite JSON data') from exc


def graph_hash(graph):
    validated = validate_graph(graph)
    data = json.dumps(validated, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()
