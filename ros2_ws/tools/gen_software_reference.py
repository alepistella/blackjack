#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
"""
Generate the tables and the figures of the software reference manual (BJ-SRM-001).

Nothing in the generated parts is typed by hand. The sources are:
  * the graph recorded from the running robot (record_system_graph.py),
  * the states and transitions of every machine (core/bj_states.py),
  * the manifests of the packages (package.xml),
  * the list of the features (data/features.json) with the requirements and
    the tests that the traceability tool finds for each (bj_trace.py).
The manual keeps its prose; this tool rewrites only what stands between a
line `<!-- GENERATED: name -->` and the next `<!-- END GENERATED -->`.

Usage: gen_software_reference.py [--check]
With --check nothing is written: the exit status is 1 when the manual or a
figure differs from what would be generated (the manual is out of date).
Needs: Graphviz (dot) for the figures.
"""

import inspect
import json
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / 'ros2_ws' / 'src'
DOC = ROOT / 'docs' / 'engineering' / 'BJ-SRM-001'
MANUAL = DOC / 'BJ-SRM-001_Software_Reference_Manual.md'
sys.path.insert(0, str(SRC / 'blackjack_base'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bj_trace  # noqa: E402, I100

from blackjack_base.core import bj_states  # noqa: E402, I100, I202

HIDDEN_TOPICS = ('/parameter_events', '/rosout')
HIDDEN_NODES = ('transform_listener_impl',)
GATEWAY = 'rosbridge_websocket'
OWN_NODES = ('base_driver', 'mcu', 'gamepad', 'supervisor')
MANUAL_MACHINES = (
    'Ugv02DriverBoard',
    'VentunoQMcu',
    'BridgeChannel',
    'Gamepad',
    'BoardLamp',
    'BridgeLink',
    'UartRelay',
    'MatrixShow',
)
# Style of the figures of a printed document: the identity of the project on a
# white reading field, as its production specification asks of handouts (dark
# fields are for covers). Dark ink, one orange accent, monospace lettering,
# square corners, as in the architecture figure of ros2_ws/docs/architecture/.
FIELD, PANEL, LINE = '#ffffff', '#f3f5f1', '#34423a'
INK, DIM, ACCENT = '#111714', '#55615a', '#d9641a'
MONO = "ui-monospace,'SF Mono',Menlo,Consolas,'DejaVu Sans Mono',monospace"
STYLE = (
    'graph [fontname="DejaVu Sans Mono" bgcolor="%s" pad=0.35 nodesep=0.28 ranksep=0.5'
    ' labelloc=t labeljust=l fontsize=12 fontcolor="%s"];'
    'node [fontname="DejaVu Sans Mono" fontsize=10 shape=box style=filled fillcolor="%s"'
    ' color="%s" penwidth=1.5 fontcolor="%s" margin="0.14,0.08"];'
    'edge [fontname="DejaVu Sans Mono" fontsize=8 color="%s" fontcolor="%s" arrowsize=0.6'
    ' penwidth=1.2];'
) % (FIELD, INK, PANEL, LINE, INK, DIM, DIM)


def title(main: str, note: str) -> str:
    """Return the label of a figure: its title in ink and a note in the dim colour."""
    return (
        'label=<<b>%s</b><br align="left"/>'
        '<font color="%s" point-size="9">%s</font><br align="left"/> >;' % (main, DIM, note)
    )


def newest_graph() -> dict:
    """Return the newest recorded graph."""
    files = sorted((DOC / 'data').glob('system_graph_*.json'))
    data = json.loads(files[-1].read_text(encoding='utf-8'))
    data['file'] = files[-1].name
    return data


def short(name: str) -> str:
    """Return a node or topic name without the namespace of the robot."""
    return name.removeprefix('/blackjack/')


def shown_nodes(graph: dict) -> list:
    """Return the nodes of the robot, without the helpers of the libraries."""
    return [n for n in graph['nodes'] if not any(h in n['name'] for h in HIDDEN_NODES)]


def table(header: list, rows: list) -> str:
    """Return a Markdown table."""
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    lines += ['| ' + ' | '.join(str(c) for c in row) + ' |' for row in rows]
    return '\n'.join(lines)


def packages() -> str:
    """Return the table of the packages, from their manifests."""
    rows = []
    for manifest in sorted(SRC.glob('*/package.xml')):
        root = ElementTree.parse(manifest).getroot()
        build = root.find('export/build_type')
        rows.append(
            [
                '`%s`' % root.findtext('name'),
                root.findtext('version'),
                build.text if build is not None else '',
                root.findtext('license'),
                ' '.join((root.findtext('description') or '').split()),
            ]
        )
    return table(['Package', 'Version', 'Build type', 'Licence', 'Content'], rows)


def features() -> str:
    """Return the two tables of the features: what each is, and the tests that cover it."""
    scope, legacy = bj_trace.read_scope(ROOT / 'ros2_ws' / 'tools' / 'trace_scope.txt')
    _, _, coverage = bj_trace.analyse(ROOT, scope, legacy)
    listed = json.loads((DOC / 'data' / 'features.json').read_text(encoding='utf-8'))
    areas = {identifier.split('-')[2] for identifier in coverage if 'SRS' in identifier}
    missing = areas - {one['area'] for one in listed}
    if missing:
        raise SystemExit('features.json lists no feature for: ' + ', '.join(sorted(missing)))
    what, tested = [], []
    for one in listed:
        prefix = 'BJ-SRS-%s-' % one['area']
        tests = {i: found for i, found in coverage.items() if i.startswith(prefix)}
        files = sorted({name.split('::')[0] for found in tests.values() for name in found})
        if not files:
            raise SystemExit('feature with no test: ' + one['feature'])
        what.append([one['feature'], one['what'], one['packages']])
        tested.append(
            [
                one['feature'],
                '%s to %s' % (one['area'] + min(tests)[-4:], one['area'] + max(tests)[-4:]),
                '%d of %d' % (sum(1 for found in tests.values() if found), len(tests)),
                ', '.join(name.rsplit('.', 1)[0] for name in files),
            ]
        )
    header = ['Feature', 'Requirements', 'With an automatic test', 'Test files']
    return (
        table(['Feature', 'What it does', 'Where'], what)
        + '\n\nThe tests of each feature. Requirements are named without the prefix `BJ-SRS-`, '
        'test files without their extension.\n\n' + table(header, tested)
    )


def nodes(graph: dict) -> str:
    """Return the table of the nodes with what each publishes, reads and serves."""
    rows = []
    for node in shown_nodes(graph):

        def names(kind: str) -> str:
            kept = [short(t) for t in node[kind] if t not in HIDDEN_TOPICS]
            return ', '.join('`%s`' % t for t in kept) or '-'

        rows.append(['`%s`' % short(node['name']), names('pub'), names('sub'), names('srv')])
    return table(['Node', 'Publishes', 'Subscribes', 'Services'], rows)


def topics(graph: dict) -> str:
    """Return the table of the topics with type and quality of service."""
    rows = []
    for name, topic in sorted(graph['topics'].items()):
        if name in HIDDEN_TOPICS:
            continue
        qos = '%s, %s, depth %s' % (topic['rel'].lower(), topic['dur'].lower(), topic['depth'])
        rows.append(
            [
                '`%s`' % short(name),
                '`%s`' % topic['type'],
                qos if topic['pubs'] else 'no publisher at the time of the record',
                ', '.join(short(p) for p in topic['pubs']) or '-',
            ]
        )
    return table(['Topic', 'Type', 'Quality of service of the publisher', 'Published by'], rows)


def frames(graph: dict) -> str:
    """Return the table of the frames."""
    rows = [
        [parent, child, 'static' if static else 'dynamic'] for parent, child, static in graph['tf']
    ]
    return table(['Parent', 'Child', 'Transform'], rows)


def parameters(graph: dict) -> str:
    """Return one table of parameters, with the values in force, for every node of ours."""
    parts = []
    for node in OWN_NODES:
        values = graph['params'].get('/blackjack/' + node, {})
        rows = [
            ['`%s`' % k, '`%s`' % (v,)]
            for k, v in sorted(values.items())
            if k != 'use_sim_time' and not k.startswith('qos_overrides')
        ]
        parts.append(
            '**Node `%s`** (%d parameters)\n\n%s'
            % (node, len(rows), table(['Parameter', 'Value in force on the rover'], rows))
        )
    return '\n\n'.join(parts)


def machine_classes() -> list:
    """Return (machine name, class of its states) for every machine of bj_states."""
    found = inspect.getmembers(bj_states, inspect.isclass)
    return [(n[: -len('States')], c) for n, c in found if hasattr(c, 'TRANSITIONS')]


def state_names(states: type) -> dict:
    """Return number to name for the states of a machine, the standard ones included."""
    names = dict(bj_states.STANDARD_STATE_NAMES)
    names.update({v: k for k, v in vars(states).items() if k.isupper() and isinstance(v, int)})
    return names


def machines() -> str:
    """Return, for the machines of the manual, the states and the declared transitions."""
    parts = []
    for name, states in machine_classes():
        if name not in MANUAL_MACHINES:
            continue
        names = state_names(states)
        rows = []
        for origin in sorted(states.TRANSITIONS):
            targets = ', '.join(
                '%d %s' % (t, names.get(t, '?')) for t in states.TRANSITIONS[origin]
            )
            rows.append(['%d %s' % (origin, names.get(origin, '?')), targets])
        doc = ' '.join((states.__doc__ or '').split())
        parts.append(
            '**%s.** %s\n\n%s\n\n![States and declared transitions of %s](figures/sm_%s.svg)'
            % (name, doc, table(['From', 'To (declared)'], rows), name, name)
        )
    return '\n\n'.join(parts)


def dot_of_nodes(graph: dict) -> str:
    """Return the graph of nodes and topics: every topic, read inside the robot or not."""
    lines = [
        'digraph g { rankdir=LR; '
        + STYLE
        + title(
            'BLACKJACK ROVER / COMPUTATION GRAPH',
            'recorded from the rover, %s. Orange: nodes of this project. '
            '&quot;&gt; page&quot;: read by the page through the gateway. '
            'Dashed: no node of the robot reads it.' % graph['file'],
        )
    ]
    kept = {n['name'] for n in shown_nodes(graph)}
    gateway = [n for n in kept if GATEWAY in n]
    for node in sorted(kept):
        own = short(node) in OWN_NODES
        lines.append(
            '"%s" [label="%s" color="%s" penwidth=%s];'
            % (node, short(node), ACCENT if own else LINE, '2.5' if own else '1.5')
        )
    for name, topic in sorted(graph['topics'].items()):
        pubs = [p for p in topic['pubs'] if p in kept]
        subs = [s for s in topic['subs'] if s in kept and s not in gateway]
        to_page = any(s in gateway for s in topic['subs'])
        if name in HIDDEN_TOPICS or not (pubs or subs):
            continue
        read = bool(pubs and (subs or to_page))
        lines.append(
            '"t%s" [label="%s%s" shape=plain style="" fontsize=8 fontcolor="%s"];'
            % (name, short(name), '  > page' if to_page else '', INK if read else DIM)
        )
        style = '' if pubs and subs else ' [style=dashed]'
        lines += ['"%s" -> "t%s"%s;' % (p, name, style) for p in pubs]
        lines += ['"t%s" -> "%s"%s;' % (name, s, style) for s in subs]
    return '\n'.join(lines + ['}'])


def dot_of_frames(graph: dict) -> str:
    """Return the tree of the frames in the language of Graphviz."""
    lines = [
        'digraph g { rankdir=TB; '
        + STYLE
        + title(
            'BLACKJACK ROVER / COORDINATE FRAMES',
            'REP 105. Solid: static transform. Dashed: dynamic transform.',
        )
    ]
    for parent, child, static in graph['tf']:
        lines.append('"%s" -> "%s" [style=%s];' % (parent, child, 'solid' if static else 'dashed'))
    return '\n'.join(lines + ['}'])


def dot_of_machine(name: str, states: type) -> str:
    """Return the declared transitions of a machine in the language of Graphviz."""
    names = state_names(states)
    seen = sorted(set(states.TRANSITIONS) | {t for ts in states.TRANSITIONS.values() for t in ts})
    direction = 'LR'
    lines = [
        'digraph g { rankdir=%s; ' % direction
        + STYLE
        + title(
            'STATE MACHINE / %s' % name,
            'declared transitions. Orange: states of this machine. Grey: common states.',
        )
    ]
    table = states.TRANSITIONS
    idle = bj_states.ST_IDLE
    spokes = [
        state
        for state in seen
        if state not in bj_states.STANDARD_STATE_NAMES
        and tuple(table.get(state, ())) == (idle,)
        and [origin for origin in table if state in table[origin]] == [idle]
    ]
    merged = spokes if len(spokes) > 6 else []
    for state in seen:
        if state in merged:
            continue
        own = state not in bj_states.STANDARD_STATE_NAMES
        lines.append(
            '"%d" [label=<<font color="%s">%d</font><br/>%s> color="%s" penwidth=%s];'
            % (
                state,
                DIM,
                state,
                names.get(state, '?'),
                ACCENT if own else LINE,
                '2.5' if own else '1.5',
            )
        )
    if merged:
        rows = '<br align="left"/>'.join(
            '<font color="%s">%d</font> %s' % (DIM, state, names.get(state, '?'))
            for state in merged
        )
        lines.append(
            '"merged" [label=<%d states entered from IDLE, each back to IDLE<br align="left"/>'
            '%s<br align="left"/>> color="%s" penwidth=2.5];' % (len(merged), rows, ACCENT)
        )
        lines.append('"%d" -> "merged" [dir=both];' % idle)
    for origin in sorted(table):
        if origin in merged:
            continue
        lines += ['"%d" -> "%d";' % (origin, t) for t in table[origin] if t not in merged]
    return '\n'.join(lines + ['}'])


def svg(dot: str) -> str:
    """Return the SVG that Graphviz draws, without the lines that change at every run."""
    drawn = subprocess.run(['dot', '-Tsvg'], input=dot, capture_output=True, text=True, check=True)
    text = re.sub(r'<!-- Generated by graphviz[^>]*-->\s*', '', drawn.stdout)
    return text.replace('font-family="DejaVu Sans Mono"', 'font-family="%s"' % MONO)


def main() -> int:
    """Write the generated parts, or with --check tell whether they are up to date."""
    check = '--check' in sys.argv[1:]
    graph = newest_graph()
    parts = {
        'packages': packages(),
        'nodes': nodes(graph),
        'topics': topics(graph),
        'frames': frames(graph),
        'parameters': parameters(graph),
        'machines': machines(),
        'features': features(),
        'source': 'Recorded from the rover: `data/%s` (%d nodes, %d topics, %d transforms).'
        % (
            graph['file'],
            len(shown_nodes(graph)),
            len([t for t in graph['topics'] if t not in HIDDEN_TOPICS]),
            len(graph['tf']),
        ),
    }
    figures = {
        'fig_nodes.svg': svg(dot_of_nodes(graph)),
        'fig_frames.svg': svg(dot_of_frames(graph)),
    }
    for name, states in machine_classes():
        figures['sm_%s.svg' % name] = svg(dot_of_machine(name, states))
    text = MANUAL.read_text(encoding='utf-8')
    new = text
    for name, content in parts.items():
        pattern = re.compile(
            r'(<!-- GENERATED: %s -->\n)(?:.*?\n)??(<!-- END GENERATED -->)' % name, re.S
        )
        if not pattern.search(new):
            print('marker missing in the manual: %s' % name)
            return 1
        new = pattern.sub(lambda m: m.group(1) + content + '\n' + m.group(2), new)
    stale = [] if new == text else [MANUAL.name]
    for name, content in figures.items():
        target = DOC / 'figures' / name
        if not target.exists() or target.read_text(encoding='utf-8') != content:
            stale.append(name)
            if not check:
                target.write_text(content, encoding='utf-8')
    if check:
        print(
            'reference manual: %s'
            % ('up to date' if not stale else 'OUT OF DATE: ' + ', '.join(stale))
        )
        return 1 if stale else 0
    MANUAL.write_text(new, encoding='utf-8')
    print('generated: %d parts, %d figures (%d changed)' % (len(parts), len(figures), len(stale)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
