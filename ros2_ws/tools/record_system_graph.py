#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Record the computation graph of the running robot for the reference manual.

Run inside the container of the robot, with the system up:

    docker exec -i <container> bash -lc "source /opt/ros/jazzy/setup.bash; \
        source /opt/blackjack/setup.bash; python3 -u -" < record_system_graph.py

The last line printed starts with JSON and holds nodes, topics with type and
quality of service, parameters with their values, and the frames seen on /tf
and /tf_static in 3 s. Save what follows JSON in
docs/engineering/BJ-SRM-001/data/system_graph_<date>.json: the manual is
generated from that file by gen_software_reference.py, never typed by hand.
A bench tool: it waits on the middleware and is not part of the robot.
"""

import json
import time

from rcl_interfaces.srv import GetParameters
from rcl_interfaces.srv import ListParameters
import rclpy
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy
from rclpy.qos import QoSProfile
from rclpy.qos import ReliabilityPolicy
from tf2_msgs.msg import TFMessage

LISTEN_S = 3.0
HIDDEN_SERVICES = ('parameter', 'get_type_description')


def spin_for(node: Node, seconds: float) -> None:
    """Let the node work for a time."""
    end = time.time() + seconds
    while time.time() < end:
        rclpy.spin_once(node, timeout_sec=0.05)


def full_name(namespace: str, name: str) -> str:
    """Return the full name of a node."""
    return namespace.rstrip('/') + '/' + name


def parameters_of(node: Node, name: str) -> dict:
    """Return name to value of the parameters of a node, or nothing when it does not answer."""
    lister = node.create_client(ListParameters, name + '/list_parameters')
    if not lister.wait_for_service(timeout_sec=1.0):
        return {}
    asked = lister.call_async(ListParameters.Request(depth=10))
    rclpy.spin_until_future_complete(node, asked, timeout_sec=2.0)
    names = sorted(asked.result().result.names) if asked.result() else []
    getter = node.create_client(GetParameters, name + '/get_parameters')
    asked = getter.call_async(GetParameters.Request(names=names))
    rclpy.spin_until_future_complete(node, asked, timeout_sec=2.0)
    values = []
    for value in asked.result().values if asked.result() else []:
        fields = (
            value.bool_value,
            value.integer_value,
            value.double_value,
            value.string_value,
            None,
            None,
            None,
            None,
            list(value.string_array_value),
        )
        values.append(fields[value.type - 1] if 1 <= value.type <= 9 else None)
    return dict(zip(names, values))


def main() -> None:
    """Record the graph and print it as one line of JSON."""
    rclpy.init()
    node = Node('doc_probe')
    frames: set = set()

    def on_transforms(message: TFMessage, static: bool) -> None:
        for one in message.transforms:
            frames.add((one.header.frame_id, one.child_frame_id, static))

    latched = QoSProfile(
        depth=50,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        reliability=ReliabilityPolicy.RELIABLE,
    )
    node.create_subscription(TFMessage, '/tf', lambda m: on_transforms(m, False), 50)
    node.create_subscription(TFMessage, '/tf_static', lambda m: on_transforms(m, True), latched)
    spin_for(node, LISTEN_S)
    graph: dict = {'nodes': [], 'topics': {}, 'params': {}}
    for name, namespace in sorted(node.get_node_names_and_namespaces()):
        if name == 'doc_probe' or name.startswith('_'):
            continue
        full = full_name(namespace, name)
        services = node.get_service_names_and_types_by_node(name, namespace)
        graph['nodes'].append(
            {
                'name': full,
                'pub': sorted(
                    t for t, _ in node.get_publisher_names_and_types_by_node(name, namespace)
                ),
                'sub': sorted(
                    t for t, _ in node.get_subscriber_names_and_types_by_node(name, namespace)
                ),
                'srv': sorted(t for t, _ in services if not any(h in t for h in HIDDEN_SERVICES)),
            }
        )
        graph['params'][full] = parameters_of(node, full)
    for topic, types in sorted(node.get_topic_names_and_types()):
        publishers = node.get_publishers_info_by_topic(topic)
        readers = node.get_subscriptions_info_by_topic(topic)
        profile = publishers[0].qos_profile if publishers else None
        graph['topics'][topic] = {
            'type': types[0],
            'pubs': sorted({full_name(p.node_namespace, p.node_name) for p in publishers}),
            'subs': sorted({full_name(s.node_namespace, s.node_name) for s in readers}),
            'rel': profile.reliability.name if profile else '',
            'dur': profile.durability.name if profile else '',
            'depth': profile.depth if profile else 0,
        }
    graph['tf'] = sorted(frames)
    print('JSON' + json.dumps(graph))
    rclpy.shutdown()


if __name__ == '__main__':
    main()
